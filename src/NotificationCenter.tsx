import { useEffect, useState } from "react";
import { ArrowLeft, Bell, CheckCheck, RefreshCw, AlertCircle, Settings2 } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { api } from "./lib/api";

type Notification = { id:string; title:string; body:string; category:string; entity_type:string|null; entity_id:string|null; read_at:string|null; created_at:string };
type Preferences = { ticket_updates:boolean; work_order_updates:boolean; sla_escalations:boolean };
const defaultPreferences:Preferences = { ticket_updates:true, work_order_updates:true, sla_escalations:true };
const preferenceOptions:{key:keyof Preferences;title:string;description:string}[] = [
 {key:"ticket_updates",title:"Ticket updates",description:"Status changes and resident-visible progress on your service requests."},
 {key:"work_order_updates",title:"Work-order updates",description:"Assignment acceptance, progress, completion and verification updates."},
 {key:"sla_escalations",title:"SLA escalations",description:"Alerts when a service request crosses its response or resolution target."},
];
const when=(v:string)=>new Date(v).toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short"});
export default function NotificationCenter() {
 const navigate=useNavigate();
 const [items,setItems]=useState<Notification[]>([]);
 const [loading,setLoading]=useState(true);
 const [busy,setBusy]=useState("");
 const [error,setError]=useState("");
 const [preferences,setPreferences]=useState<Preferences>(defaultPreferences);
 const [preferencesLoading,setPreferencesLoading]=useState(true);
 const [preferencesSaving,setPreferencesSaving]=useState(false);
 const [preferencesSaved,setPreferencesSaved]=useState(false);
 async function load(){setLoading(true);setError("");try{const r=await api<{data:Notification[]}>("/notifications");setItems(r.data);}catch(e){setError(e instanceof Error?e.message:"Unable to load notifications");}finally{setLoading(false);}}
 async function loadPreferences(){setPreferencesLoading(true);try{const r=await api<{data:Preferences}>("/notification-preferences");setPreferences({...defaultPreferences,...r.data});}catch(e){setError(e instanceof Error?e.message:"Unable to load notification preferences");}finally{setPreferencesLoading(false);}}
 useEffect(()=>{void load();void loadPreferences();},[]);
 async function markRead(id:string){setBusy(id);setError("");try{await api("/notifications/"+id+"/read",{method:"POST"});setItems(v=>v.map(n=>n.id===id?{...n,read_at:new Date().toISOString()}:n));}catch(e){setError(e instanceof Error?e.message:"Unable to update notification");}finally{setBusy("");}}
 async function markAll(){for(const n of items.filter(x=>!x.read_at)){await markRead(n.id);}}
 async function savePreferences(){setPreferencesSaving(true);setError("");setPreferencesSaved(false);try{const r=await api<{data:Preferences}>("/notification-preferences",{method:"PUT",body:JSON.stringify(preferences)});setPreferences(r.data);setPreferencesSaved(true);}catch(e){setError(e instanceof Error?e.message:"Unable to save notification preferences");}finally{setPreferencesSaving(false);}}
 function togglePreference(key:keyof Preferences){setPreferences(current=>({...current,[key]:!current[key]}));setPreferencesSaved(false);}
 const unread=items.filter(n=>!n.read_at).length;
 return <div className="ops-page">
  <header className="ops-top"><button className="ops-back" onClick={()=>navigate("/")}><ArrowLeft size={17}/> Home</button><div className="ops-brand">beamline <span>· Notifications</span></div><button className="ops-refresh" onClick={()=>{void load();void loadPreferences();}}><RefreshCw size={15}/> Refresh</button></header>
  <main className="ops-content">
   <div className="ops-heading"><div><div className="eyebrow">PERSONAL INBOX</div><h1>Notifications</h1><p>Assignment alerts, ticket updates and service escalations for your account.</p></div><button className="ops-primary" disabled={!unread||!!busy} onClick={()=>void markAll()}><CheckCheck size={16}/> Mark all read</button></div>
   {error&&<div className="ops-error" role="alert"><AlertCircle size={16}/>{error}</div>}
   <section className="panel" style={{padding:20,marginBottom:20}}>
    <div className="timeline-head"><div><h2><Settings2 size={17} style={{verticalAlign:"-3px",marginRight:7}}/>In-app notification preferences</h2><p>Choose which categories appear in your personal inbox. Essential security and account messages are not controlled here.</p></div></div>
    {preferencesLoading?<div className="ops-empty">Loading preferences…</div>:<div style={{display:"grid",gap:12,marginTop:14}}>
     {preferenceOptions.map(option=><label key={option.key} style={{display:"flex",gap:12,alignItems:"flex-start",cursor:"pointer",padding:"10px 0",borderBottom:"1px solid #EEF0F3"}}>
      <input type="checkbox" checked={preferences[option.key]} onChange={()=>togglePreference(option.key)} style={{width:18,height:18,marginTop:2}}/>
      <span><b>{option.title}</b><small style={{display:"block",color:"#64748B",marginTop:3}}>{option.description}</small></span>
     </label>)}
     <div className="action-buttons" style={{alignItems:"center"}}><button className="ops-primary" disabled={preferencesLoading||preferencesSaving} onClick={()=>void savePreferences()}>{preferencesSaving?"Saving…":"Save preferences"}</button>{preferencesSaved&&<small role="status" style={{color:"#15803D"}}>Preferences saved</small>}</div>
    </div>}
   </section>
   <div className="ops-summary"><div><small>Total</small><b>{items.length}</b></div><div><small>Unread</small><b>{unread}</b></div><div><small>Read</small><b>{items.length-unread}</b></div><div><small>Latest</small><b>{items[0]?when(items[0].created_at).split(",")[0]:"—"}</b></div></div>
   {loading?<div className="ops-empty">Loading notifications…</div>:items.length===0?<section className="panel ops-empty"><Bell size={26}/><b>You’re all caught up</b><span>New assignment and ticket updates will appear here.</span></section>:<div className="work-grid">{items.map(n=><section key={n.id} className="panel" style={{padding:20,display:"grid",gap:10,borderLeft:n.read_at?"1px solid #E5E7EB":"3px solid #6366F1"}}>
    <div className="detail-top"><div><span className="ticket-id">{n.category.replaceAll("_"," ").toUpperCase()}</span>{!n.read_at&&<span className="ticket-state">UNREAD</span>}<h2>{n.title}</h2></div></div>
    <p>{n.body}</p><small style={{color:"#9CA3AF"}}>{when(n.created_at)}</small>
    {!n.read_at&&<div className="action-buttons"><button disabled={busy===n.id} onClick={()=>void markRead(n.id)}>{busy===n.id?"Updating…":"Mark as read"}</button></div>}
   </section>)}</div>}
  </main>
 </div>;
}
