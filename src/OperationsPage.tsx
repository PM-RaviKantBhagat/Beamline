import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, Plus, RefreshCw, Search, Clock3, AlertTriangle, CheckCircle2, CircleDot, X } from "lucide-react";
import { api, API_BASE } from "./lib/api";
import {
  deleteOfflineTicketDraft,
  listOfflineTicketDrafts,
  saveOfflineTicketDraft,
  updateOfflineTicketDraftError,
  type OfflineTicketDraft,
  type TicketDraftPayload,
} from "./lib/offlineTicketQueue";

type Ticket = {
 id:string; ticket_number:number; title:string; description:string; category:string; priority:string; status:string;
 location_scope:string; location_label:string|null; flat_id:string|null; reporter_user_id:string; assignee_user_id:string|null;
 vendor_id:string|null; response_due_at:string|null; resolution_due_at:string|null; resident_visible_update:string|null;
 created_at:string; updated_at:string; reporter_name:string;
};
type Event = {id:string;event_type:string;from_status:string|null;to_status:string|null;message:string|null;visibility:string;created_at:string;actor_name:string};
type WorkOrder = {id:string;status:string;instructions:string;due_at:string|null;eta_at:string|null;completion_notes:string|null;decline_reason:string|null;created_at:string;assignee_name:string};
type Attachment = {id:string;original_filename:string;content_type:string;byte_size:number;sha256_hex:string;created_at:string;retention_until:string|null;content_deleted_at:string|null;uploaded_by_name?:string};
type VoiceIntake = {id:string;original_filename:string;transcript:string|null;transcription_status:string;ticket_id:string|null;retention_until?:string|null;content_deleted_at?:string|null};
type SimilarTicket = {id:string;ticket_number:number;title:string;category:string;location_label:string|null;status:string;title_similarity:number;same_location:boolean};
const states=["new","triaged","assigned","scheduled","acknowledged","in_progress","waiting_for_parts","waiting_for_resident","waiting_for_approval","resolved_pending_confirmation","closed","reopened","cancelled"];
const label=(s:string)=>s.replaceAll("_"," ");
const date=(v:string|null)=>v?new Date(v).toLocaleString("en-IN",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"}):"Not set";
const priorityClass=(p:string)=>p==="P0"?"p0":p==="P1"?"p1":p==="P2"?"p2":"p3";

export default function OperationsPage({role,userId}:{role:string;userId:string}) {
 const [tickets,setTickets]=useState<Ticket[]>([]),[selected,setSelected]=useState<Ticket|null>(null),[events,setEvents]=useState<Event[]>([]),[workOrders,setWorkOrders]=useState<WorkOrder[]>([]),[attachments,setAttachments]=useState<Attachment[]>([]);
 const [filter,setFilter]=useState("all"),[query,setQuery]=useState(""),[loading,setLoading]=useState(true),[error,setError]=useState("");
 const [creating,setCreating]=useState(false),[saving,setSaving]=useState(false);
 const [offlineDrafts,setOfflineDrafts]=useState<OfflineTicketDraft[]>([]);
 const syncingDrafts=useRef(false);
 const [title,setTitle]=useState(""),[description,setDescription]=useState(""),[category,setCategory]=useState("Plumbing"),[priority,setPriority]=useState("P2"),[location,setLocation]=useState(""),[locationScope,setLocationScope]=useState(["owner","tenant"].includes(role)?"flat":"common_area");
 const [update,setUpdate]=useState("");
 const [similarTickets,setSimilarTickets]=useState<SimilarTicket[]>([]),[incidentSelection,setIncidentSelection]=useState<string[]>([]),[incidentTitle,setIncidentTitle]=useState("Repeat service issue");
 const [voiceIntake,setVoiceIntake]=useState<VoiceIntake|null>(null),[voiceTranscript,setVoiceTranscript]=useState(""),[voiceTitle,setVoiceTitle]=useState("Voice complaint"),[voiceCategory,setVoiceCategory]=useState("Other"),[voiceBusy,setVoiceBusy]=useState(false),[voiceTranscriptionConsent,setVoiceTranscriptionConsent]=useState(false);
 const [assignees,setAssignees]=useState<{staff:{id:string;name:string;role:string}[];vendors:{id:string;name:string;category:string}[]}>({staff:[],vendors:[]});
 const [assigneeKind,setAssigneeKind]=useState("vendor");
 const [assigneeId,setAssigneeId]=useState("");
 const [instructions,setInstructions]=useState("");
 const [dueAt,setDueAt]=useState("");
 const [etaAt,setEtaAt]=useState("");
 const manager=["manager","secretary","president","security_head"].includes(role);
 async function load(){setLoading(true);setError("");try{const r=await api<{data:Ticket[]}>("/tickets");setTickets(r.data);if(selected){const d=await api<{data:{ticket:Ticket;events:Event[];work_orders:WorkOrder[]}}>(`/tickets/${selected.id}`);setSelected(d.data.ticket);setEvents(d.data.events);setWorkOrders(d.data.work_orders||[]);const a=await api<{data:Attachment[]}>(`/tickets/${selected.id}/attachments`);setAttachments(a.data);if(manager){const s=await api<{data:SimilarTicket[]}>(`/tickets/${selected.id}/similar`);setSimilarTickets(s.data);}}}catch(e){setError(e instanceof Error?e.message:"Unable to load tickets");}finally{setLoading(false);}}
 // Mount-time bootstrap: later mutations call load() directly to refresh the current ticket view.
 // eslint-disable-next-line react-hooks/exhaustive-deps
 useEffect(()=>{void load();if(manager){api<{data:{staff:{id:string;name:string;role:string}[];vendors:{id:string;name:string;category:string}[]}}>("/operations/assignees").then(r=>setAssignees(r.data)).catch(e=>setError(e instanceof Error?e.message:"Unable to load assignees"));}},[]);

 // Register one connection listener per authenticated account; its callbacks use that account id.
 // eslint-disable-next-line react-hooks/exhaustive-deps
 useEffect(()=>{
  let active=true;
  const refresh=async()=>{
    try { const drafts=await listOfflineTicketDrafts(userId); if(active) setOfflineDrafts(drafts); }
    catch(e){ if(active) setError(e instanceof Error?e.message:"Unable to read locally saved complaints"); }
  };
  const sync=async()=>{
    if(!navigator.onLine||syncingDrafts.current)return;
    syncingDrafts.current=true;
    try {
      const drafts=await listOfflineTicketDrafts(userId);
      for(const draft of drafts){
        try {
          await api("/tickets",{method:"POST",headers:{"Idempotency-Key":draft.idempotencyKey},body:JSON.stringify(draft.payload)});
          await deleteOfflineTicketDraft(draft.id);
        } catch(e) {
          const message=e instanceof Error?e.message:"Unable to sync this complaint";
          await updateOfflineTicketDraftError(draft.id,message).catch(()=>undefined);
          if(e instanceof TypeError||!navigator.onLine) break;
        }
      }
      const remaining=await listOfflineTicketDrafts(userId);
      if(active) setOfflineDrafts(remaining);
      if(remaining.length<drafts.length&&active) void load();
    } catch(e) {
      if(active) setError(e instanceof Error?e.message:"Unable to sync saved complaints");
    } finally { syncingDrafts.current=false; }
  };
  const sessionRestored=()=>{void sync();};
  void refresh();
  // On initial mount App has already verified /auth/me; after offline reload, wait
  // for the explicit revalidation event before sending any queued mutation.
  if(navigator.onLine) void sync();
  window.addEventListener("beamline:session-restored",sessionRestored);
  return ()=>{active=false;window.removeEventListener("beamline:session-restored",sessionRestored);};
 },[userId]);
 const filtered=useMemo(()=>tickets.filter(t=>(filter==="all"||t.status===filter)&&(`${t.ticket_number} ${t.title} ${t.category} ${t.location_label||""}`).toLowerCase().includes(query.toLowerCase())),[tickets,filter,query]);
 async function openTicket(t:Ticket){setSelected(t);setEvents([]);setWorkOrders([]);setAttachments([]);setSimilarTickets([]);setIncidentSelection([]);try{const d=await api<{data:{ticket:Ticket;events:Event[];work_orders:WorkOrder[]}}>(`/tickets/${t.id}`);setSelected(d.data.ticket);setEvents(d.data.events);setWorkOrders(d.data.work_orders||[]);const a=await api<{data:Attachment[]}>(`/tickets/${t.id}/attachments`);setAttachments(a.data);if(manager){const s=await api<{data:SimilarTicket[]}>(`/tickets/${t.id}/similar`);setSimilarTickets(s.data);}}catch(e){setError(e instanceof Error?e.message:"Unable to open ticket");}}
 async function create(){
  setSaving(true);setError("");
  const payload:TicketDraftPayload = {
    title,description,category,priority,
    location_scope:locationScope as "flat"|"common_area",
    location_label:location||(locationScope==="flat"?"Inside my flat":"Society common area")
  };
  const idempotencyKey = "ticket-" + crypto.randomUUID();
  try {
    if (!navigator.onLine) {
      const draft = await saveOfflineTicketDraft(userId,idempotencyKey,payload);
      setOfflineDrafts(current=>[...current,draft]);
      setCreating(false);setTitle("");setDescription("");setLocation("");
      setError("Complaint saved on this device. It will be submitted automatically when you reconnect.");
      return;
    }
    try {
      await api("/tickets",{method:"POST",headers:{"Idempotency-Key":idempotencyKey},body:JSON.stringify(payload)});
      setCreating(false);setTitle("");setDescription("");setLocation("");
      await load();
    } catch (requestError) {
      if (requestError instanceof TypeError || !navigator.onLine) {
        const draft = await saveOfflineTicketDraft(userId,idempotencyKey,payload);
        setOfflineDrafts(current=>[...current,draft]);
        setCreating(false);setTitle("");setDescription("");setLocation("");
        setError("Connection interrupted. Your complaint is saved on this device and will retry automatically.");
      } else {
        throw requestError;
      }
    }
  } catch(e) {
    setError(e instanceof Error?e.message:"Unable to create or save the complaint");
  } finally {
    setSaving(false);
  }
}
 async function transition(to_status:string){if(!selected)return;setSaving(true);setError("");try{await api(`/tickets/${selected.id}/transition`,{method:"POST",body:JSON.stringify({to_status,reason:update||null,resident_update:update||null})});setUpdate("");await load();}catch(e){setError(e instanceof Error?e.message:"Unable to update ticket");}finally{setSaving(false);}}

 async function createIncident(){if(!selected)return;setSaving(true);setError("");try{const ids=[selected.id,...incidentSelection];await api("/incidents",{method:"POST",body:JSON.stringify({title:incidentTitle,category:selected.category,summary:"Potential repeat issue group created from similar ticket review.",ticket_ids:ids})});setIncidentSelection([]);const s=await api<{data:SimilarTicket[]}>(`/tickets/${selected.id}/similar`);setSimilarTickets(s.data);}catch(e){setError(e instanceof Error?e.message:"Unable to create incident");}finally{setSaving(false);}}
 async function uploadVoice(file:File){setVoiceBusy(true);setError("");try{const form=new FormData();form.append("file",file);form.append("consent_to_transcribe",String(voiceTranscriptionConsent));const r=await api<{data:VoiceIntake}>("/voice-intakes",{method:"POST",body:form});setVoiceIntake(r.data);setVoiceTranscript(r.data.transcript||"");setVoiceTranscriptionConsent(false);}catch(e){setError(e instanceof Error?e.message:"Unable to upload voice complaint");}finally{setVoiceBusy(false);}}
 async function saveVoiceTranscript(){if(!voiceIntake)return;setVoiceBusy(true);setError("");try{const r=await api<{data:VoiceIntake}>(`/voice-intakes/${voiceIntake.id}/transcript`,{method:"PUT",body:JSON.stringify({transcript:voiceTranscript})});setVoiceIntake({...voiceIntake,...r.data});}catch(e){setError(e instanceof Error?e.message:"Unable to save transcript");}finally{setVoiceBusy(false);}}
 async function convertVoiceToTicket(){if(!voiceIntake)return;setVoiceBusy(true);setError("");try{if(voiceIntake.transcription_status!=="transcribed")await saveVoiceTranscript();const r=await api<{data:{ticket:Ticket}}>(`/voice-intakes/${voiceIntake.id}/ticket`,{method:"POST",body:JSON.stringify({title:voiceTitle,category:voiceCategory,priority:"P2",location_scope:["owner","tenant"].includes(role)?"flat":"common_area",location_label:["owner","tenant"].includes(role)?"Inside my flat":"Society common area"})});setVoiceIntake(null);setVoiceTranscript("");setVoiceTranscriptionConsent(false);await load();await openTicket(r.data.ticket);}catch(e){setError(e instanceof Error?e.message:"Unable to create ticket from voice complaint");}finally{setVoiceBusy(false);}}
 async function uploadEvidence(file:File){if(!selected)return;setSaving(true);setError("");try{const form=new FormData();form.append("file",file);const result=await api<{data:Attachment}>(`/tickets/${selected.id}/attachments`,{method:"POST",body:form});setAttachments(current=>[...current,result.data]);}catch(e){setError(e instanceof Error?e.message:"Unable to upload evidence");}finally{setSaving(false);}}
 async function verifyWork(id:string){setSaving(true);setError("");try{await api("/work-orders/"+id+"/verify",{method:"POST"});await load();}catch(e){setError(e instanceof Error?e.message:"Unable to verify work");}finally{setSaving(false);}}
  async function assign(){if(!selected)return;setSaving(true);setError("");try{await api(`/tickets/${selected.id}/assign`,{method:"POST",body:JSON.stringify({assignee_user_id:assigneeKind==="staff"?assigneeId:null,vendor_id:assigneeKind==="vendor"?assigneeId:null,instructions,due_at:dueAt?new Date(dueAt).toISOString():null,eta_at:etaAt?new Date(etaAt).toISOString():null})});setInstructions("");setDueAt("");setEtaAt("");await load();}catch(e){setError(e instanceof Error?e.message:"Unable to assign work");}finally{setSaving(false);}}
 const next=selected?({new:["triaged"],triaged:["assigned","scheduled"],assigned:["acknowledged"],scheduled:["acknowledged"],acknowledged:["in_progress","waiting_for_parts"],in_progress:["waiting_for_parts","waiting_for_resident","resolved_pending_confirmation"],waiting_for_parts:["in_progress","resolved_pending_confirmation"],waiting_for_resident:["in_progress","resolved_pending_confirmation"],resolved_pending_confirmation:["closed","reopened"],closed:["reopened"],reopened:["triaged"]} as Record<string,string[]>)[selected.status]||[]:[];
 return <div className="ops-page">
  <header className="ops-top"><button className="ops-back" onClick={()=>window.location.assign("/")}><ArrowLeft size={17}/> Home</button><div className="ops-brand">beamline <span>· Core operations</span></div><button className="ops-refresh" onClick={()=>void load()}><RefreshCw size={15}/> Refresh</button></header>
  <main className="ops-content">
   <div className="ops-heading"><div><div className="eyebrow">PHASE 02 · CORE OPERATIONS</div><h1>Tickets & service requests</h1><p>One issue, one accountable owner, one traceable lifecycle.</p></div><div className="ops-heading-actions"><label className="ops-secondary">Voice complaint<input type="file" accept="audio/*" disabled={voiceBusy} onChange={e=>{const file=e.target.files?.[0];if(file)void uploadVoice(file);e.currentTarget.value="";}}/></label><label className="voice-consent"><input type="checkbox" checked={voiceTranscriptionConsent} onChange={e=>setVoiceTranscriptionConsent(e.target.checked)}/> Send recording to the configured speech-to-text provider for a draft transcript. I will review it before ticket creation.</label><button className="ops-primary" onClick={()=>setCreating(true)}><Plus size={16}/> New complaint</button></div></div>
   {error&&<div className="ops-error"><AlertTriangle size={16}/>{error}</div>}
   {offlineDrafts.length>0&&<section className="panel" style={{padding:18,marginBottom:18}} aria-live="polite">
    <div className="timeline-head"><h3>Saved on this device · {offlineDrafts.length}</h3><span>{navigator.onLine?"Syncing when connected":"Waiting for connection"}</span></div>
    <p className="modal-note">These complaint drafts stay in this browser for up to 7 days and are associated with your signed-in account. Do not use this feature on a shared or untrusted device; local browser storage is not encrypted at rest. Drafts submit with an idempotency key when the connection returns.</p>
    {offlineDrafts.map(draft=><div key={draft.id} className="resident-update"><b>{draft.payload.title}</b><p>{draft.payload.category} · {label(draft.payload.location_scope)} · Saved {new Date(draft.createdAt).toLocaleString("en-IN")}</p>{draft.lastError&&<small>{draft.lastError}</small>}<div className="action-buttons"><button onClick={()=>void deleteOfflineTicketDraft(draft.id).then(()=>setOfflineDrafts(current=>current.filter(item=>item.id!==draft.id))).catch(e=>setError(e instanceof Error?e.message:"Unable to remove saved complaint"))}>Discard saved draft</button></div></div>)}
    {navigator.onLine&&<div className="action-buttons"><button onClick={()=>window.dispatchEvent(new Event("online"))}>Retry sync now</button></div>}
   </section>}
   {voiceIntake&&<section className="panel detail-actions voice-intake-panel"><div className="timeline-head"><h3>Voice complaint intake</h3><span>{voiceIntake.original_filename} · {voiceIntake.transcription_status==="transcribed"?"automatic transcript ready for review":voiceIntake.transcription_status==="failed"?"automatic transcription failed":"manual transcript required"}</span></div><p className="modal-note">Audio is stored securely. Review and correct the transcript below before creating the ticket. When speech-to-text is not configured or cannot process the audio, enter the transcript manually.</p><p>{voiceIntake.content_deleted_at?<small>Recording expired under the society retention policy; transcript and ticket history remain available.</small>:<a href={`${API_BASE}/voice-intakes/${voiceIntake.id}/download`} target="_blank" rel="noreferrer">Play or download original recording</a>}</p>{voiceIntake.retention_until&&!voiceIntake.content_deleted_at&&<small>Recording scheduled for deletion {date(voiceIntake.retention_until)}</small>}<label>Complaint transcript<textarea value={voiceTranscript} onChange={e=>setVoiceTranscript(e.target.value)} placeholder="Enter the words from the voice recording…"/></label><label>Ticket title<input value={voiceTitle} onChange={e=>setVoiceTitle(e.target.value)}/></label><label>Category<select value={voiceCategory} onChange={e=>setVoiceCategory(e.target.value)}>{["Plumbing","Electrical","Lift","Housekeeping","Water supply","Garbage","Security","Common area","Fire / life safety","Carpentry","Civil / masonry","Other"].map(x=><option key={x}>{x}</option>)}</select></label><div className="action-buttons"><button disabled={voiceBusy||voiceTranscript.trim().length<8} onClick={()=>void saveVoiceTranscript()}>Save transcript</button><button disabled={voiceBusy||voiceTranscript.trim().length<8||voiceTitle.trim().length<4} onClick={()=>void convertVoiceToTicket()}>Create ticket from voice</button><button disabled={voiceBusy} onClick={()=>setVoiceIntake(null)}>Cancel</button></div></section>}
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
      <div className="detail-actions"><div className="timeline-head"><h3>Photos & evidence</h3><span>{attachments.length} files · max 10 MB each</span></div><label>Add evidence<input type="file" accept="image/jpeg,image/png,image/webp,application/pdf,text/plain" disabled={saving} onChange={e=>{const file=e.target.files?.[0];if(file)void uploadEvidence(file);e.currentTarget.value="";}}/></label>{attachments.length===0?<p className="modal-note">No evidence has been attached yet.</p>:attachments.map(a=><div className="resident-update" key={a.id}><b>{a.original_filename}</b><p>{a.content_type} · {(a.byte_size/1024).toFixed(0)} KB · {date(a.created_at)}</p>{a.content_deleted_at?<small>Expired under the society retention policy · metadata retained</small>:<><a href={`${API_BASE}/tickets/${selected.id}/attachments/${a.id}/download`} target="_blank" rel="noreferrer">Download evidence</a>{a.retention_until&&<small>Scheduled for deletion {date(a.retention_until)}</small>}</>}</div>)}</div>
      {manager&&<div className="detail-actions"><div className="timeline-head"><h3>Possible repeat issues</h3><span>Similarity suggestions · review before grouping</span></div>{similarTickets.length===0?<p className="modal-note">No similar open tickets found for this category.</p>:similarTickets.map(t=><label key={t.id} className="incident-match"><input type="checkbox" checked={incidentSelection.includes(t.id)} onChange={e=>setIncidentSelection(current=>e.target.checked?[...current,t.id]:current.filter(id=>id!==t.id))}/><span><b>BL-{String(t.ticket_number).padStart(4,"0")} · {t.title}</b><small>{t.location_label||"Location not set"} · {Math.round(t.title_similarity*100)}% title similarity · {t.same_location?"same location":"different location"}</small></span></label>)}{incidentSelection.length>0&&<><label>Incident title<input value={incidentTitle} onChange={e=>setIncidentTitle(e.target.value)}/></label><div className="action-buttons"><button disabled={saving||incidentTitle.trim().length<4} onClick={()=>void createIncident()}>Group selected tickets into incident ({incidentSelection.length+1})</button></div></>}</div>}
      {selected.resident_visible_update&&<div className="resident-update"><b>Resident-visible update</b><p>{selected.resident_visible_update}</p></div>}
      {!manager&&["owner","tenant"].includes(role)&&["closed","resolved_pending_confirmation"].includes(selected.status)&&<div className="detail-actions"><p>This request can be reopened if the issue is still unresolved.</p><label>Why does it need to be reopened?<textarea value={update} onChange={e=>setUpdate(e.target.value)} placeholder="Explain what remains unresolved."/></label><div className="action-buttons"><button disabled={saving||update.trim().length<5} onClick={()=>void transition("reopened")}>Reopen request</button></div></div>}
      {manager&&next.length>0&&<div className="detail-actions"><label>Update / reason (optional)<textarea value={update} onChange={e=>setUpdate(e.target.value)} placeholder="Add a clear update for the resident or internal reason"/></label><div className="action-buttons">{next.map(s=><button key={s} disabled={saving} onClick={()=>void transition(s)}>{label(s)}</button>)}</div></div>}
      <div className="timeline-head"><h3>Activity timeline</h3><span>Immutable ticket events</span></div>
      <div className="ticket-timeline">{events.map(e=><div className="timeline-item" key={e.id}><span className="timeline-dot"/><div><b>{label(e.event_type)}{e.to_status? ` · ${label(e.to_status)}`:""}</b><p>{e.message||"—"}</p><small>{e.actor_name} · {date(e.created_at)}</small></div></div>)}</div>
     </>}
    </section>
   </div>
  </main>
  {creating&&<div className="ops-modal-backdrop" onClick={()=>setCreating(false)}><section className="ops-modal" onClick={e=>e.stopPropagation()}><div className="modal-head"><div><div className="eyebrow">RESIDENT SERVICE REQUEST</div><h2>Raise a complaint</h2></div><button className="ops-close" onClick={()=>setCreating(false)}><X size={17}/></button></div><label>Issue title<input value={title} onChange={e=>setTitle(e.target.value)} placeholder="e.g. Water leakage near Tower B lift"/></label><label>What happened?<textarea value={description} onChange={e=>setDescription(e.target.value)} placeholder="Describe the issue and any useful details."/></label><div className="modal-fields"><label>Category<select value={category} onChange={e=>setCategory(e.target.value)}>{["Plumbing","Electrical","Lift","Housekeeping","Water supply","Garbage","Security","Common area","Fire / life safety","Carpentry","Civil / masonry","Other"].map(x=><option key={x}>{x}</option>)}</select></label><label>Priority<select value={priority} onChange={e=>setPriority(e.target.value)}><option>P3</option><option>P2</option><option>P1</option><option>P0</option></select></label></div><label>Issue location<select value={locationScope} onChange={e=>setLocationScope(e.target.value)}><option value="common_area">Common area / shared facility</option>{["owner","tenant"].includes(role)&&<option value="flat">Inside my flat</option>}</select></label><label>Location details<input value={location} onChange={e=>setLocation(e.target.value)} placeholder={locationScope==="flat"?"Room / area inside your flat":"Tower / floor / common area"}/></label><div className="modal-footer"><button className="ops-cancel" onClick={()=>setCreating(false)}>Cancel</button><button className="ops-primary" disabled={saving||title.length<4||description.length<8} onClick={()=>void create()}>{saving?"Submitting…":"Submit complaint"}</button></div><p className="modal-note"><CheckCircle2 size={13}/> Your request will be recorded with a ticket ID and auditable event history.</p></section></div>}
 </div>;
}
