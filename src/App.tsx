import { useEffect, useState, type ReactNode } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { AlertCircle, Bell, Building2, ClipboardList, Clock3, CreditCard, FileText, LayoutDashboard, LogOut, Menu, ShieldCheck, Users, Wrench, X, type LucideIcon } from "lucide-react";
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
const committee = ["manager","secretary","president","security_head"];
const everyone = [...committee,"treasurer","owner","tenant","vendor","direct_staff"];
type Page = { label: string; path: string; icon: LucideIcon; roles: string[]; render: (role: string, userId: string) => ReactNode };
// Route visibility only. The API and database policies enforce what each role can read or change.
const pages: Page[] = [
  { label: "Command centre", path: "/manager", icon: LayoutDashboard, roles: [...committee,"treasurer"], render: role => <CommandCenter role={role}/> },
  { label: "Resident home", path: "/home", icon: Building2, roles: ["owner","tenant"], render: role => <ResidentHome role={role}/> },
  { label: "My work", path: "/my-work", icon: ClipboardList, roles: ["vendor","direct_staff","security_head"], render: role => <MyWorkPage role={role}/> },
  { label: "Tickets", path: "/tickets", icon: FileText, roles: everyone, render: (role,userId) => <OperationsPage role={role} userId={userId}/> },
  { label: "Notifications", path: "/notifications", icon: Bell, roles: everyone, render: () => <NotificationCenter/> },
  { label: "SLA settings", path: "/sla", icon: Clock3, roles: committee, render: () => <SlaSettings/> },
];
const upcoming = [
  { label: "Residents & flats", icon: Users, note: "Phase 2", roles: ["manager","secretary","president"] },
  { label: "Assets & maintenance", icon: Wrench, note: "Phase 3", roles: ["manager","treasurer","president","secretary"] },
  { label: "Finance", icon: CreditCard, note: "Phase 4", roles: ["manager","treasurer","president","secretary"] },
  { label: "Governance", icon: FileText, note: "Phase 5", roles: ["manager","secretary","president"] },
];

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
  const [error, setError] = useState(""), [menuOpen, setMenuOpen] = useState(false);
  const [isOnline, setIsOnline] = useState(() => typeof navigator === "undefined" ? true : navigator.onLine);
  const [offlineOnly, setOfflineOnly] = useState(false);
  const location = useLocation(), navigate = useNavigate();
  useEffect(() => {
    const offline = () => {
      setIsOnline(false);
      setOfflineOnly(true);
    };
    const online = () => {
      setIsOnline(true);
      api<UserContext>("/auth/me").then(user => {
        sessionStorage.setItem("beamline:last-user-context", JSON.stringify(user));
        setSession({ user });
        setOfflineOnly(false);
        setError("");
        // Do not release queued resident mutations until the server has revalidated the session.
        window.dispatchEvent(new Event("beamline:session-restored"));
      }).catch(() => {
        setOfflineOnly(true);
        setError("Connection restored, but the server session could not be verified yet. Local drafts remain on this device.");
      });
    };
    window.addEventListener("online", online);
    window.addEventListener("offline", offline);
    return () => { window.removeEventListener("online", online); window.removeEventListener("offline", offline); };
  }, []);
  useEffect(() => {
    api<UserContext>("/auth/me").then(user => {
      sessionStorage.setItem("beamline:last-user-context", JSON.stringify(user));
      setSession({ user });
    }).catch(() => {
      if (!navigator.onLine) {
        try {
          const saved = sessionStorage.getItem("beamline:last-user-context");
          if (saved) {
            const user = JSON.parse(saved) as UserContext;
            if (user.user_id && user.society_id && user.role) {
              setSession({ user });
              setOfflineOnly(true);
            }
          }
        } catch {
          sessionStorage.removeItem("beamline:last-user-context");
        }
      }
    }).finally(() => setCheckingSession(false));
  }, []);
  async function signOut() {
    setError("");
    // Leave the workspace only after the server has revoked the session.
    try { await api("/auth/logout", { method: "POST" }); setSession(null); sessionStorage.removeItem("beamline:last-user-context"); setOfflineOnly(false); setMenuOpen(false); navigate("/", { replace: true }); }
    catch { setError("Could not sign you out. Check your connection and try again."); setMenuOpen(false); }
  }
  function open(path: string) { navigate(path); setMenuOpen(false); }
  if (checkingSession) return <main className="login-page"><div className="login-card"><Brand/><p className="muted">Checking your secure session…</p></div></main>;
  if (!session) return <Login onLogin={next => { setSession(next); sessionStorage.setItem("beamline:last-user-context", JSON.stringify(next.user)); setOfflineOnly(false); setError(""); }}/>;

  const role = session.user.role;
  const roleLabel = roleAccounts.find(r => r.role === role)?.label || role.replaceAll("_", " ");
  const allowed = pages.filter(page => page.roles.includes(role));
  const current = allowed.find(page => page.path === location.pathname);
  // Offline-only mode exposes the local complaint workspace; cached context never grants API access.
  if (offlineOnly && current?.path !== "/tickets") return <Navigate to="/tickets" replace/>;
  // Each role's first page is its home. Unknown or unavailable routes go there.
  if (!current) return <Navigate to={offlineOnly ? "/tickets" : allowed[0].path} replace/>;
  const later = upcoming.filter(item => item.roles.includes(role));
  return <div className="app-shell">
    <aside className={menuOpen ? "sidebar open" : "sidebar"}>
      <div className="sidebar-top"><Brand/><button className="icon-btn mobile-close" onClick={() => setMenuOpen(false)} aria-label="Close menu"><X size={18}/></button></div>
      <div className="society-switch"><span className="society-avatar">{session.user.society_name.slice(0,1)}</span><span className="society-name"><b>{session.user.society_name}</b><small>Residential society</small></span></div>
      <nav aria-label="Main">
        <div className="nav-group"><div className="nav-label">WORKSPACE</div>{allowed.map(({ path, label, icon: Icon }) => <button key={path} className={path === current.path ? "nav-item active" : "nav-item"} aria-current={path === current.path ? "page" : undefined} onClick={() => open(path)}><Icon size={17}/>{label}</button>)}</div>
        {later.length > 0 && <div className="nav-group"><div className="nav-label">COMING LATER</div>{later.map(({ label, icon: Icon, note }) => <button key={label} className="nav-item" disabled title={`Not built yet (${note})`}><Icon size={17}/>{label}<span className="nav-soon">{note}</span></button>)}</div>}
      </nav>
      <div className="sidebar-bottom"><div className="profile"><div className="avatar">{roleLabel.slice(0,1).toUpperCase()}</div><div className="profile-copy"><b>{roleLabel}</b><small>Demo account</small></div></div><button className="nav-item" onClick={() => void signOut()}><LogOut size={17}/>Sign out</button></div>
    </aside>
    {menuOpen && <button className="scrim" aria-label="Close menu" onClick={() => setMenuOpen(false)}/>}
    <div className="main-area">{!isOnline && <div className="error banner" role="status" aria-live="polite"><AlertCircle size={16}/>You are offline. Previously loaded screens may remain available; sign-in, updates and new requests need a connection.</div>}{error && <div className="error banner" role="alert"><AlertCircle size={16}/>{error}</div>}{current.render(role, session.user.user_id)}</div>
    <nav className="mobile-tabs" aria-label="Quick links">{allowed.slice(0,3).map(({ path, label, icon: Icon }) => <button key={path} className={path === current.path ? "selected" : ""} onClick={() => open(path)}><Icon size={18}/><span>{label}</span></button>)}<button onClick={() => setMenuOpen(true)} aria-expanded={menuOpen}><Menu size={18}/><span>Menu</span></button></nav>
  </div>;
}
export default App;
