import { useEffect, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Activity, AlertCircle, Bell, Building2, CalendarDays, Check, ChevronDown, CircleHelp, ClipboardList, Command, CreditCard, FileText, LayoutDashboard, LogOut, Menu, Search, Settings, ShieldCheck, Users, Wrench, X, Clock3 } from "lucide-react";
import { api, login, type Session, type UserContext } from "./lib/api";
import OperationsPage from "./OperationsPage";
import CommandCenter from "./CommandCenter";
import MyWorkPage from "./MyWorkPage";
import ResidentHome from "./ResidentHome";
import NotificationCenter from "./NotificationCenter";
import SlaSettings from "./SlaSettings";

const roleAccounts = [
  { role: "manager", label: "Society manager", email: "manager@greenwood.demo" },
  { role: "secretary", label: "Secretary", email: "secretary@greenwood.demo" },
  { role: "treasurer", label: "Treasurer", email: "treasurer@greenwood.demo" },
  { role: "owner", label: "Resident owner", email: "resident@greenwood.demo" },
  { role: "tenant", label: "Resident tenant", email: "tenant@greenwood.demo" },
  { role: "vendor", label: "Vendor", email: "vendor@greenwood.demo" },
  { role: "direct_staff", label: "Society staff", email: "staff@greenwood.demo" },
];
const nav = [
  { label: "WORKSPACE", items: [
    { label: "Platform overview", path: "/manager", icon: LayoutDashboard, phase: 1, roles: ["manager","secretary","treasurer","president","owner","tenant","vendor","direct_staff","security_head"] },
    { label: "Tickets & tasks", path: "/tickets", icon: ClipboardList, phase: 2, roles: ["manager","secretary","treasurer","president","owner","tenant","vendor","direct_staff","security_head"] },
    { label: "Resident home", path: "/home", icon: Building2, phase: 2, roles: ["owner","tenant"] },
    { label: "Assets & maintenance", path: "/assets", icon: Wrench, phase: 3, roles: ["manager","treasurer","president","secretary"] },
    { label: "My work", path: "/my-work", icon: ClipboardList, phase: 2, roles: ["vendor","direct_staff","security_head"] },
    { label: "Notifications", path: "/notifications", icon: Bell, phase: 2, roles: ["manager","secretary","treasurer","president","owner","tenant","vendor","direct_staff","security_head"] },
    { label: "SLA settings", path: "/sla", icon: Clock3, phase: 2, roles: ["manager","secretary","president","security_head"] },
  ] },
  { label: "SOCIETY", items: [
    { label: "Residents & flats", path: "/residents", icon: Users, phase: 2, roles: ["manager","secretary","president"] },
    { label: "Finance", path: "/collections", icon: CreditCard, phase: 4, roles: ["manager","treasurer","president","secretary"] },
    { label: "Governance", path: "/governance", icon: FileText, phase: 5, roles: ["manager","secretary","president"] },
  ] },
];
type Overview = { data: { name: string; flat_count: number | null; tower_count: number }; meta: { source: string } };

function Brand() { return <div className="brand"><span className="brand-mark"><i/><i/><i/></span><span>beamline</span></div>; }
function Login({ onLogin }: { onLogin: (s: Session) => void }) {
  const [role, setRole] = useState("manager"), [busy, setBusy] = useState(false), [error, setError] = useState("");
  const selected = roleAccounts.find(x => x.role === role)!;
  async function submit() {
    setBusy(true); setError("");
    try { onLogin(await login(selected.email, "GreenwoodDemo!2026", selected.role)); }
    catch (e) { setError(e instanceof Error ? e.message : "Unable to sign in. Check that the API is running."); }
    finally { setBusy(false); }
  }
  return <main className="login-page"><div className="login-card"><Brand/><div className="eyebrow">SOCIETY OPERATIONS PLATFORM</div><h1>One place to run<br/>your entire society.</h1><p className="muted">Sign in to your Greenwood Residency workspace.</p><label className="field-label" htmlFor="role">Choose a demo workspace role</label><select id="role" value={role} onChange={e => setRole(e.target.value)}>{roleAccounts.map(a => <option value={a.role} key={a.role}>{a.label}</option>)}</select><div className="demo-note"><ShieldCheck size={16}/> Synthetic demo account · server authenticated</div>{error && <div className="error"><AlertCircle size={16}/>{error}</div>}<button className="primary full" disabled={busy} onClick={submit}>{busy ? "Signing in…" : "Continue to beamline"}</button><p className="tiny center">DEMO MODE · SYNTHETIC DATA ONLY</p></div></main>;
}
function App() {
  const [session, setSession] = useState<Session | null>(null), [checkingSession, setCheckingSession] = useState(true);
  const [overview, setOverview] = useState<Overview | null>(null), [error, setError] = useState(""), [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation(), navigate = useNavigate();
  useEffect(() => {
    api<UserContext>("/auth/me").then(user => setSession({ user })).catch(() => undefined).finally(() => setCheckingSession(false));
  }, []);
  useEffect(() => {
    if (!session) return;
    if (location.pathname === "/") navigate("/manager", { replace: true });
    api<Overview>("/society/overview").then(setOverview).catch(e => { setError(e.message); if (String(e.message).includes("session")) signOut(); });
  }, [session]);
  function signIn(next: Session) { setSession(next); setError(""); }
  function signOut() { void api("/auth/logout", { method: "POST" }); setSession(null); setOverview(null); navigate("/"); }
  if (checkingSession) return <main className="login-page"><div className="login-card"><Brand/><p className="muted">Checking your secure session…</p></div></main>;
  if (!session) return <Login onLogin={signIn}/>;
  const roleLabel = roleAccounts.find(r => r.role === session.user.role)?.label || session.user.role;
  if (location.pathname === "/tickets") return <OperationsPage role={session.user.role}/>;
  if (location.pathname === "/manager") return <CommandCenter role={session.user.role}/>;
  if (location.pathname === "/my-work") return <MyWorkPage role={session.user.role}/>;
  if (location.pathname === "/home") return <ResidentHome role={session.user.role}/>;
  if (location.pathname === "/notifications") return <NotificationCenter/>;
  if (location.pathname === "/sla") return <SlaSettings/>;
  const visibleNav = nav.map(group => ({ ...group, items: group.items.filter(item => item.roles.includes(session.user.role)) })).filter(group => group.items.length > 0);
  return <div className="app-shell">
    <aside className={mobileOpen ? "sidebar open" : "sidebar"}>
      <div className="sidebar-top"><Brand/><button className="icon-btn mobile-close" onClick={() => setMobileOpen(false)} aria-label="Close navigation"><X size={18}/></button></div>
      <div className="society-switch"><span className="society-avatar">G</span><span className="society-name"><b>{session.user.society_name}</b><small>Residential society</small></span><ChevronDown size={15}/></div>
      <nav>{visibleNav.map(group => <div className="nav-group" key={group.label}><div className="nav-label">{group.label}</div>{group.items.map(item => { const Icon = item.icon; const active = location.pathname === item.path; return <button key={item.path} className={active ? "nav-item active" : "nav-item"} disabled={!["/tickets","/my-work","/home","/notifications","/sla"].includes(item.path)} title={!["/tickets","/my-work","/home","/notifications","/sla"].includes(item.path) ? (item.phase > 2 ? `Available in Phase ${item.phase}` : "This workspace is being implemented in Phase 2") : undefined} onClick={() => { if (["/tickets","/my-work","/home","/notifications","/sla"].includes(item.path)) navigate(item.path); setMobileOpen(false); }}><Icon size={17}/>{item.label}{item.phase > 1 && <span className="nav-soon">Phase {item.phase}</span>}</button>; })}</div>)}</nav>
      <div className="sidebar-bottom"><button className="nav-item" disabled title="Society settings are scheduled for a later phase"><Settings size={17}/>Settings <span className="nav-soon">Later</span></button><button className="nav-item" disabled title="Help centre is not available in Phase 1"><CircleHelp size={17}/>Help & support <span className="nav-soon">Later</span></button><div className="profile"><div className="avatar">{roleLabel.slice(0,1)}</div><div className="profile-copy"><b>{roleLabel}</b><small>{session.user.role}</small></div><button className="icon-btn" onClick={signOut} title="Sign out" aria-label="Sign out"><LogOut size={16}/></button></div></div>
    </aside>
    {mobileOpen && <button className="scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)}/>}
    <div className="main-area"><header className="topbar"><div className="top-left"><button className="icon-btn menu-btn" onClick={() => setMobileOpen(true)} aria-label="Open navigation"><Menu size={19}/></button><div className="crumb">Workspace <span>/</span> <b>Command centre</b></div></div><div className="top-actions"><div className="demo-pill"><span/> DEMO MODE</div><button className="icon-btn search-btn" aria-label="Search unavailable in Phase 1" title="Search is coming with Core Operations" disabled><Search size={18}/></button><button className="icon-btn notification" aria-label="Notifications unavailable in Phase 1" title="Notifications are coming with Core Operations" disabled><Bell size={18}/></button><div className="top-avatar">{roleLabel.slice(0,1)}</div></div></header>
    <main className="content"><div className="page-heading"><div><div className="eyebrow">MONDAY, 28 DECEMBER 2026</div><h1>Good afternoon<span>,</span> {roleLabel.split(" ")[0].toLowerCase()}.</h1><p>Here’s the operational foundation of your society, all in one view.</p></div><button className="outline" onClick={() => window.location.reload()}><Activity size={16}/> Refresh data</button></div>
    {error && <div className="error banner"><AlertCircle size={16}/>{error}</div>}
    <div className="notice"><div className="notice-icon"><ShieldCheck size={18}/></div><div><b>Greenwood Residency · Demo workspace</b><p>You're viewing synthetic data. Role permissions are verified by the API and database policies.</p></div><span className="notice-tag">PHASE 1</span></div>
    <section className="stats-grid">
      <Stat label="Total homes" value={overview?.data.flat_count != null ? String(overview.data.flat_count).padStart(2,"0") : "—"} hint="Across all residential floors" icon={<Building2 size={18}/>} />
      <Stat label="Residential towers" value={overview ? String(overview.data.tower_count).padStart(2,"0") : "—"} hint="Society hierarchy" icon={<LayoutDashboard size={18}/>} />
      <Stat label="Platform status" value={overview ? "Connected" : "Loading"} hint="API and database connection" icon={<ShieldCheck size={18}/>} tone="green"/>
      <Stat label="Active role" value={session.user.role.replace("_"," ")} hint="Verified server membership" icon={<Users size={18}/>} />
    </section>
    <div className="work-grid"><section className="panel overview-panel"><div className="panel-head"><div><div className="eyebrow">YOUR WORKSPACE</div><h2>Society overview</h2></div><span className="live-label"><i/> API CONNECTED</span></div><div className="overview-body"><div className="overview-emblem"><Building2 size={27}/></div><div><h3>{overview?.data.name || session.user.society_name}</h3><p>Residential community · Asia/Kolkata</p></div></div><div className="overview-footer"><div><small>Society ID</small><b className="mono">{session.user.society_id.slice(0,8)}…</b></div><div><small>Data source</small><b>PostgreSQL</b></div><div><small>Access context</small><b>{session.user.role}</b></div></div></section>
    <section className="panel checklist"><div className="panel-head"><div><div className="eyebrow">PLATFORM FOUNDATION</div><h2>What's in place</h2></div><span className="phase-chip">PHASE 1</span></div><div className="check-row"><span className="check-icon"><Check size={14}/></span><div><b>Authenticated session</b><small>Signed server-side access token</small></div><span className="status-text">Active</span></div><div className="check-row"><span className="check-icon"><Check size={14}/></span><div><b>Society context</b><small>Verified membership and role</small></div><span className="status-text">Active</span></div><div className="check-row"><span className="check-icon"><Check size={14}/></span><div><b>Tenant data boundary</b><small>PostgreSQL row-level security</small></div><span className="status-text">Enabled</span></div><div className="check-row pending"><span className="pending-icon"><CalendarDays size={14}/></span><div><b>Operations workspace</b><small>Tickets, tasks and daily planning</small></div><span className="pending-text">Next phase</span></div></section></div>
    <section className="panel modules"><div className="panel-head"><div><div className="eyebrow">THE FULL PLATFORM</div><h2>One operating system. Every society workflow.</h2><p>Modules unlock as their end-to-end workflows are implemented and tested.</p></div></div><div className="module-grid"><Module icon={<ClipboardList/>} title="Operations" detail="Tickets, tasks, SLAs & planner" phase="02"/><Module icon={<Wrench/>} title="Assets & maintenance" detail="Assets, AMCs & preventive care" phase="03"/><Module icon={<CreditCard/>} title="Finance & workforce" detail="Collections, payouts & staff" phase="04"/><Module icon={<FileText/>} title="Governance" detail="Documents, meetings & compliance" phase="05"/><Module icon={<Activity/>} title="AI & knowledge" detail="Cited answers and safe actions" phase="06"/><Module icon={<Command/>} title="Evaluation & metrics" detail="Quality, security and release" phase="07"/></div></section>
    <footer>beamline <span>·</span> Society operations, clearly managed. <span className="footer-right">Synthetic demo environment</span></footer></main></div>
    <nav className="mobile-tabs" aria-label="Mobile navigation"><button className="selected" onClick={() => navigate("/manager")}><LayoutDashboard size={18}/><span>Overview</span></button><button onClick={() => navigate("/tickets")}><ClipboardList size={18}/><span>Work</span></button><button disabled title="Assets unlock in Phase 3"><Wrench size={18}/><span>Assets</span></button><button onClick={signOut}><LogOut size={18}/><span>Sign out</span></button></nav>
  </div>;
}
function Stat({label,value,hint,icon,tone}:{label:string;value:string;hint:string;icon:ReactNode;tone?:string}) { return <div className="stat-card"><div className="stat-top"><span>{label}</span><span className="stat-icon">{icon}</span></div><strong className={tone === "green" ? "green-value" : ""}>{value}</strong><small>{hint}</small></div>; }
function Module({icon,title,detail,phase}:{icon:React.ReactNode;title:string;detail:string;phase:string}) { return <div className="module-card"><div className="module-icon">{icon}</div><div className="module-copy"><b>{title}</b><small>{detail}</small></div><span className="module-phase">PHASE {phase}</span></div>; }
export default App;
