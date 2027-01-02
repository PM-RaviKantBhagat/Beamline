import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Plus, RefreshCw, Search, Clock3, AlertTriangle, CheckCircle2, CircleDot, X } from "lucide-react";
import { api } from "./lib/api";

type Ticket = {
 id:string; ticket_number:number; title:string; description:string; category:string; priority:string; status:string;
 location_scope:string; location_label:string|null; flat_id:string|null; reporter_user_id:string; assignee_user_id:string|null;
 vendor_id:string|null; response_due_at:string|null; resolution_due_at:string|null; resident_visible_update:string|null;
 created_at:string; updated_at:string; reporter_name:string;
};
type Event = {id:string;event_type:string;from_status:string|null;to_status:string|null;message:string|null;visibility:string;created_at:string;actor_name:string};
type WorkOrder = {id:string;status:string;instructions:string;due_at:string|null;eta_at:string|null;completion_notes:string|null;decline_reason:string|null;created_at:string;assignee_name:string};
const states=["new","triaged","assigned","scheduled","acknowledged","in_progress","waiting_for_parts","waiting_for_resident","waiting_for_approval","resolved_pending_confirmation","closed","reopened","cancelled"];
const label=(s:string)=>s.replaceAll("_"," ");
const date=(v:string|null)=>v?new Date(v).toLocaleString("en-IN",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"}):"Not set";
const priorityClass=(p:string)=>p==="P0"?"p0":p==="P1"?"p1":p==="P2"?"p2":"p3";

export default function OperationsPage({role}:{role:string}) {
 const [tickets,setTickets]=useState<Ticket[]>([]),[selected,setSelected]=useState<Ticket|null>(null),[events,setEvents]=useState<Event[]>([]),[workOrders,setWorkOrders]=useState<WorkOrder[]>([]);
 const [filter,setFilter]=useState("all"),[query,setQuery]=useState(""),[loading,setLoading]=useState(true),[error,setError]=useState("");
 const [creating,setCreating]=useState(false),[saving,setSaving]=useState(false);
 const [title,setTitle]=useState(""),[description,setDescription]=useState(""),[category,setCategory]=useState("Plumbing"),[priority,setPriority]=useState("P2"),[location,setLocation]=useState("");
 const [update,setUpdate]=useState("");
 const [assignees,setAssignees]=useState<{staff:{id:string;name:string;role:string}[];vendors:{id:string;name:string;category:string}[]}>({staff:[],vendors:[]});
 const [assigneeKind,setAssigneeKind]=useState("vendor");
 const [assigneeId,setAssigneeId]=useState("");
 const [instructions,setInstructions]=useState("");
 const [dueAt,setDueAt]=useState("");
 const [etaAt,setEtaAt]=useState("");
 const manager=["manager","secretary","president","security_head"].includes(role);
 async function load(){setLoading(true);setError("");try{const r=await api<{data:Ticket[]}>("/tickets");setTickets(r.data);if(selected){const d=await api<{data:{ticket:Ticket;events:Event[];work_orders:WorkOrder[]}}>(`/tickets/${selected.id}`);setSelected(d.data.ticket);setEvents(d.data.events);setWorkOrders(d.data.work_orders||[]);}}catch(e){setError(e instanceof Error?e.message:"Unable to load tickets");}finally{setLoading(false);}}
 useEffect(()=>{void load();if(manager){api<{data:{staff:{id:string;name:string;role:string}[];vendors:{id:string;name:string;category:string}[]}}>("/operations/assignees").then(r=>setAssignees(r.data)).catch(e=>setError(e instanceof Error?e.message:"Unable to load assignees"));}},[]);
 const filtered=useMemo(()=>tickets.filter(t=>(filter==="all"||t.status===filter)&&(`${t.ticket_number} ${t.title} ${t.category} ${t.location_label||""}`).toLowerCase().includes(query.toLowerCase())),[tickets,filter,query]);
 async function openTicket(t:Ticket){setSelected(t);try{const d=await api<{data:{ticket:Ticket;events:Event[]}}>(`/tickets/${t.id}`);setSelected(d.data.ticket);setEvents(d.data.events);}catch(e){setError(e instanceof Error?e.message:"Unable to open ticket");}}
 async function create(){setSaving(true);setError("");try{await api("/tickets",{method:"POST",body:JSON.stringify({title,description,category,priority,location_scope:"common_area",location_label:location||"Society common area"})});setCreating(false);setTitle("");setDescription("");setLocation("");await load();}catch(e){setError(e instanceof Error?e.message:"Unable to create ticket");}finally{setSaving(false);}}
 async function transition(to_status:string){if(!selected)return;setSaving(true);setError("");try{await api(`/tickets/${selected.id}/transition`,{method:"POST",body:JSON.stringify({to_status,reason:update||null,resident_update:update||null})});setUpdate("");await load();}catch(e){setError(e instanceof Error?e.message:"Unable to update ticket");}finally{setSaving(false);}}

 async function verifyWork(id:string){setSaving(true);setError("");try{await api("/work-orders/"+id+"/verify",{method:"POST"});await load();}catch(e){setError(e instanceof Error?e.message:"Unable to verify work");}finally{setSaving(false);}}
  async function assign(){if(!selected)return;setSaving(true);setError("");try{await api(`/tickets/${selected.id}/assign`,{method:"POST",body:JSON.stringify({assignee_user_id:assigneeKind==="staff"?assigneeId:null,vendor_id:assigneeKind==="vendor"?assigneeId:null,instructions,due_at:dueAt?new Date(dueAt).toISOString():null,eta_at:etaAt?new Date(etaAt).toISOString():null})});setInstructions("");setDueAt("");setEtaAt("");await load();}catch(e){setError(e instanceof Error?e.message:"Unable to assign work");}finally{setSaving(false);}}
 const next=selected?({new:["triaged"],triaged:["assigned","scheduled"],assigned:["acknowledged"],scheduled:["acknowledged"],acknowledged:["in_progress","waiting_for_parts"],in_progress:["waiting_for_parts","waiting_for_resident","resolved_pending_confirmation"],waiting_for_parts:["in_progress","resolved_pending_confirmation"],waiting_for_resident:["in_progress","resolved_pending_confirmation"],resolved_pending_confirmation:["closed","reopened"],closed:["reopened"],reopened:["triaged"]} as Record<string,string[]>)[selected.status]||[]:[];
 return <div className="ops-page">
  <header className="ops-top"><button className="ops-back" onClick={()=>window.location.assign("/manager")}><ArrowLeft size={17}/> Command centre</button><div className="ops-brand">beamline <span>· Core operations</span></div><button className="ops-refresh" onClick={()=>void load()}><RefreshCw size={15}/> Refresh</button></header>
  <main className="ops-content">
   <div className="ops-heading"><div><div className="eyebrow">PHASE 02 · CORE OPERATIONS</div><h1>Tickets & service requests</h1><p>One issue, one accountable owner, one traceable lifecycle.</p></div><button className="ops-primary" onClick={()=>setCreating(true)}><Plus size={16}/> New complaint</button></div>
   {error&&<div className="ops-error"><AlertTriangle size={16}/>{error}</div>}
   <div className="ops-summary"><div><small>Visible tickets</small><b>{tickets.length}</b></div><div><small>Open</small><b>{tickets.filter(t=>!["closed","cancelled"].includes(t.status)).length}</b></div><div><small>Critical</small><b>{tickets.filter(t=>t.priority==="P0"&&!["closed","cancelled"].includes(t.status)).length}</b></div><div><small>Awaiting confirmation</small><b>{tickets.filter(t=>t.status==="resolved_pending_confirmation").length}</b></div></div>
   <div className="ops-layout">
    <section className="ops-list panel"><div className="ops-list-head"><div><h2>Service requests</h2><p>Prioritized by severity and age</p></div><span className="ops-count">{filtered.length} shown</span></div>
     <div className="ops-tools"><div className="ops-search"><Search size={15}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search tickets"/></div><select value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All statuses</option>{states.map(s=><option key={s} value={s}>{label(s)}</option>)}</select></div>
     {loading?<div className="ops-empty">Loading service requests…</div>:filtered.length===0?<div className="ops-empty">No tickets match this view.</div>:filtered.map(t=><button key={t.id} className={selected?.id===t.id?"ticket-row selected":"ticket-row"} onClick={()=>void openTicket(t)}>
      <div className="ticket-row-top"><span className="ticket-id">BL-{String(t.ticket_number).padStart(4,"0")}</span><span className={`priority ${priorityClass(t.priority)}`}>{t.priority}</span><span className="ticket-state">{label(t.status)}</span></div>
      <b>{t.title}</b><p>{t.category} · {t.location_label||"Society"}</p><div className="ticket-meta"><span>{t.reporter_name}</span><span>{date(t.created_at)}</span></div>
     </button>)}
    </section>
    <section className="ops-detail panel">
     {!selected?<div className="ops-empty detail-empty"><CircleDot size={24}/><b>Select a service request</b><span>Its status, timeline and next actions will appear here.</span></div>:<>
      <div className="detail-top"><div><span className="ticket-id">BL-{String(selected.ticket_number).padStart(4,"0")}</span><span className={`priority ${priorityClass(selected.priority)}`}>{selected.priority}</span><h2>{selected.title}</h2><p>{selected.category} · {selected.location_label||"Society common area"}</p></div><button className="ops-close" onClick={()=>setSelected(null)}><X size={16}/></button></div>
      <div className="detail-description">{selected.description}</div>
      <div className="sla-grid"><div><small><Clock3 size={13}/> First response due</small><b>{date(selected.response_due_at)}</b></div><div><small><AlertTriangle size={13}/> Resolution due</small><b>{date(selected.resolution_due_at)}</b></div></div>
      {manager&&<div className="detail-actions"><div className="timeline-head"><h3>Assign work</h3><span>Create an auditable work order</span></div><label>Assign to<select value={assigneeKind} onChange={e=>{setAssigneeKind(e.target.value);setAssigneeId("");}}><option value="vendor">External vendor</option><option value="staff">Society staff</option></select></label><label>{assigneeKind==="vendor"?"Vendor":"Staff member"}<select value={assigneeId} onChange={e=>setAssigneeId(e.target.value)}><option value="">Choose {assigneeKind==="vendor"?"a vendor":"a staff member"}</option>{(assigneeKind==="vendor"?assignees.vendors:assignees.staff).map(a=><option key={a.id} value={a.id}>{a.name}{ "category" in a&&a.category? " · "+a.category:""}</option>)}</select></label><label>Work instructions<textarea value={instructions} onChange={e=>setInstructions(e.target.value)} placeholder="Describe the required inspection, repair or service. Include access/safety notes." /></label><div className="modal-fields"><label>Due by<input type="datetime-local" value={dueAt} onChange={e=>setDueAt(e.target.value)}/></label><label>Initial ETA<input type="datetime-local" value={etaAt} onChange={e=>setEtaAt(e.target.value)}/></label></div><div className="action-buttons"><button disabled={saving||!assigneeId||instructions.trim().length<5} onClick={()=>void assign()}>{saving?"Assigning…":"Create work order & assign"}</button></div><p className="modal-note">The assignee receives the work order in My Work. Ticket ownership and activity history are updated together.</p></div>}

      {workOrders.length>0&&<div className="detail-actions"><div className="timeline-head"><h3>Assigned work orders</h3><span>{workOrders.length} recorded</span></div>{workOrders.map(w=><div key={w.id} className="resident-update"><b>{w.assignee_name} · {label(w.status)}</b><p>{w.instructions}</p><small>Due {date(w.due_at)} · ETA {date(w.eta_at)}</small>{w.decline_reason&&<p>Declined: {w.decline_reason}</p>}{w.completion_notes&&<p><b>Completion report:</b> {w.completion_notes}</p>}{manager&&w.status==="completed"&&<div className="action-buttons"><button disabled={saving} onClick={()=>void verifyWork(w.id)}>Verify completion & close ticket</button></div>}</div>)}</div>}
      {selected.resident_visible_update&&<div className="resident-update"><b>Resident-visible update</b><p>{selected.resident_visible_update}</p></div>}
      {manager&&next.length>0&&<div className="detail-actions"><label>Update / reason (optional)<textarea value={update} onChange={e=>setUpdate(e.target.value)} placeholder="Add a clear update for the resident or internal reason"/></label><div className="action-buttons">{next.map(s=><button key={s} disabled={saving} onClick={()=>void transition(s)}>{label(s)}</button>)}</div></div>}
      <div className="timeline-head"><h3>Activity timeline</h3><span>Immutable ticket events</span></div>
      <div className="ticket-timeline">{events.map(e=><div className="timeline-item" key={e.id}><span className="timeline-dot"/><div><b>{label(e.event_type)}{e.to_status? ` · ${label(e.to_status)}`:""}</b><p>{e.message||"—"}</p><small>{e.actor_name} · {date(e.created_at)}</small></div></div>)}</div>
     </>}
    </section>
   </div>
  </main>
  {creating&&<div className="ops-modal-backdrop" onClick={()=>setCreating(false)}><section className="ops-modal" onClick={e=>e.stopPropagation()}><div className="modal-head"><div><div className="eyebrow">RESIDENT SERVICE REQUEST</div><h2>Raise a complaint</h2></div><button className="ops-close" onClick={()=>setCreating(false)}><X size={17}/></button></div><label>Issue title<input value={title} onChange={e=>setTitle(e.target.value)} placeholder="e.g. Water leakage near Tower B lift"/></label><label>What happened?<textarea value={description} onChange={e=>setDescription(e.target.value)} placeholder="Describe the issue and any useful details."/></label><div className="modal-fields"><label>Category<select value={category} onChange={e=>setCategory(e.target.value)}>{["Plumbing","Electrical","Lift","Housekeeping","Water supply","Garbage","Security","Common area","Fire / life safety","Carpentry","Civil / masonry","Other"].map(x=><option key={x}>{x}</option>)}</select></label><label>Priority<select value={priority} onChange={e=>setPriority(e.target.value)}><option>P3</option><option>P2</option><option>P1</option><option>P0</option></select></label></div><label>Location<input value={location} onChange={e=>setLocation(e.target.value)} placeholder="Tower / floor / common area"/></label><div className="modal-footer"><button className="ops-cancel" onClick={()=>setCreating(false)}>Cancel</button><button className="ops-primary" disabled={saving||title.length<4||description.length<8} onClick={()=>void create()}>{saving?"Submitting…":"Submit complaint"}</button></div><p className="modal-note"><CheckCircle2 size={13}/> Your request will be recorded with a ticket ID and auditable event history.</p></section></div>}
 </div>;
}
