import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, ArrowRight, ClipboardList, Plus, RefreshCw } from "lucide-react";
import { api } from "./lib/api";

type Ticket = {
  id: string;
  ticket_number: number;
  title: string;
  description: string;
  category: string;
  priority: string;
  status: string;
  location_label: string | null;
  resident_visible_update: string | null;
  created_at: string;
  resolution_due_at: string | null;
};

const pretty = (value: string) => value.replaceAll("_", " ").replace(/\b\w/g, c => c.toUpperCase());
const date = (value: string | null) => value
  ? new Date(value).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })
  : "Not scheduled";

export default function ResidentHome({ role }: { role: string }) {
  const navigate = useNavigate();
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const response = await api<{ data: Ticket[] }>("/tickets");
      setTickets(response.data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load your requests.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);
  const open = tickets.filter(t => !["closed", "cancelled"].includes(t.status));
  const closed = tickets.filter(t => ["closed", "cancelled"].includes(t.status));

  return <div className="ops-page">
    <header className="ops-top">
      <button className="ops-back" onClick={() => navigate("/manager")}>beamline</button>
      <div className="ops-brand">Resident home <span>· {pretty(role)}</span></div>
      <button className="ops-refresh" onClick={() => void load()}><RefreshCw size={15}/> Refresh</button>
    </header>
    <main className="ops-content">
      <div className="ops-heading">
        <div><div className="eyebrow">YOUR SOCIETY · RESIDENT SERVICES</div><h1>Your requests, in one place.</h1>
          <p>Raise an issue, follow its progress and read updates from your society team.</p></div>
        <button className="ops-primary" onClick={() => navigate("/tickets?new=1")}><Plus size={16}/> Raise a request</button>
      </div>
      {error && <div className="ops-error"><AlertCircle size={16}/>{error}</div>}
      <div className="ops-summary">
        <div><small>Open requests</small><b>{open.length}</b></div>
        <div><small>Awaiting closure</small><b>{tickets.filter(t => t.status === "resolved_pending_confirmation").length}</b></div>
        <div><small>Closed requests</small><b>{closed.length}</b></div>
        <div><small>Total requests</small><b>{tickets.length}</b></div>
      </div>
      <div className="timeline-head"><h2>Recent requests</h2><span>Only requests visible to your account</span></div>
      {loading ? <div className="ops-empty">Loading your requests…</div> : tickets.length === 0
        ? <section className="panel ops-empty"><ClipboardList size={26}/><b>No requests yet</b><span>When you raise a complaint, its progress will appear here.</span><button className="ops-primary" onClick={() => navigate("/tickets?new=1")}>Raise your first request</button></section>
        : <div className="work-grid">{tickets.map(t => <section className="panel" key={t.id} style={{padding:22,display:"grid",gap:12}}>
          <div className="detail-top"><div><span className="ticket-id">BL-{String(t.ticket_number).padStart(4,"0")}</span><span className="ticket-state">{pretty(t.status)}</span><h2>{t.title}</h2></div></div>
          <p>{t.description}</p>
          <div className="sla-grid"><div><small>Category</small><b>{t.category}</b></div><div><small>Priority</small><b>{t.priority}</b></div><div><small>Reported</small><b>{date(t.created_at)}</b></div><div><small>Target resolution</small><b>{date(t.resolution_due_at)}</b></div></div>
          {t.resident_visible_update && <div className="resident-update"><b>Latest society update</b><p>{t.resident_visible_update}</p></div>}
          <div className="action-buttons"><button onClick={() => navigate("/tickets?ticket="+t.id)}>View request & timeline <ArrowRight size={15}/></button></div>
        </section>)}</div>}
    </main>
  </div>;
}
