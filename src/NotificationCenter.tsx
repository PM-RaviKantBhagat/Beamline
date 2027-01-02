import { useEffect, useState } from "react";
import { ArrowLeft, Bell, CheckCheck, RefreshCw, AlertCircle } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { api } from "./lib/api";

type Notification = { id:string; title:string; body:string; category:string; entity_type:string|null; entity_id:string|null; read_at:string|null; created_at:string };
const when=(v:string)=>new Date(v).toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short"});
export default function NotificationCenter() {
 const navigate=useNavigate();
 const [items,setItems]=useState<Notification[]>([]);
 const [loading,setLoading]=useState(true);
 const [busy,setBusy]=useState("");
 const [error,setError]=useState("");
 async function load(){setLoading(true);setError("");try{const r=await api<{data:Notification[]}>("/notifications");setItems(r.data);}catch(e){setError(e instanceof Error?e.message:"Unable to load notifications");}finally{setLoading(false);}}
 useEffect(()=>{void load();},[]);
 async function markRead(id:string){setBusy(id);setError("");try{await api("/notifications/"+id+"/read",{method:"POST"});setItems(v=>v.map(n=>n.id===id?{...n,read_at:new Date().toISOString()}:n));}catch(e){setError(e instanceof Error?e.message:"Unable to update notification");}finally{setBusy("");}}
 async function markAll(){for(const n of items.filter(x=>!x.read_at)){await markRead(n.id);}}
 const unread=items.filter(n=>!n.read_at).length;
 return <div className="ops-page">
  <header className="ops-top"><button className="ops-back" onClick={()=>navigate("/manager")}><ArrowLeft size={17}/> Workspace</button><div className="ops-brand">beamline <span>· Notifications</span></div><button className="ops-refresh" onClick={()=>void load()}><RefreshCw size={15}/> Refresh</button></header>
  <main className="ops-content">
   <div className="ops-heading"><div><div className="eyebrow">PERSONAL INBOX</div><h1>Notifications</h1><p>Assignment alerts, ticket updates and service escalations for your account.</p></div><button className="ops-primary" disabled={!unread||!!busy} onClick={()=>void markAll()}><CheckCheck size={16}/> Mark all read</button></div>
   <div className="ops-summary"><div><small>Total</small><b>{items.length}</b></div><div><small>Unread</small><b>{unread}</b></div><div><small>Read</small><b>{items.length-unread}</b></div><div><small>Latest</small><b>{items[0]?when(items[0].created_at).split(",")[0]:"—"}</b></div></div>
   {error&&<div className="ops-error"><AlertCircle size={16}/>{error}</div>}
   {loading?<div className="ops-empty">Loading notifications…</div>:items.length===0?<section className="panel ops-empty"><Bell size={26}/><b>You’re all caught up</b><span>New assignment and ticket updates will appear here.</span></section>:<div className="work-grid">{items.map(n=><section key={n.id} className="panel" style={{padding:20,display:"grid",gap:10,borderLeft:n.read_at?"1px solid #E5E7EB":"3px solid #6366F1"}}>
    <div className="detail-top"><div><span className="ticket-id">{n.category.replaceAll("_"," ").toUpperCase()}</span>{!n.read_at&&<span className="ticket-state">UNREAD</span>}<h2>{n.title}</h2></div></div>
    <p>{n.body}</p><small style={{color:"#9CA3AF"}}>{when(n.created_at)}</small>
    {!n.read_at&&<div className="action-buttons"><button disabled={busy===n.id} onClick={()=>void markRead(n.id)}>{busy===n.id?"Updating…":"Mark as read"}</button></div>}
   </section>)}</div>}
  </main>
 </div>;
}
