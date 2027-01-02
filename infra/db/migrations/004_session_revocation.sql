-- beamline Phase 1 hardening — server-side session revocation
-- Logout records the token id here; the API rejects any token whose id is listed.
create table if not exists revoked_sessions (
  session_id uuid primary key,
  society_id uuid not null references societies(id) on delete restrict,
  user_id uuid not null references users(id) on delete restrict,
  expires_at timestamptz not null,
  revoked_at timestamptz not null default now()
);
create index if not exists revoked_sessions_expires_idx on revoked_sessions(expires_at);

alter table revoked_sessions enable row level security;
alter table revoked_sessions force row level security;

-- A user can revoke and look up only their own sessions. There are deliberately no update or
-- delete policies or grants, so the runtime role can never un-revoke a session.
drop policy if exists revoked_sessions_read_own on revoked_sessions;
create policy revoked_sessions_read_own on revoked_sessions for select using (
  society_id=app_society_id() and user_id=app_user_id()
);
drop policy if exists revoked_sessions_insert_own on revoked_sessions;
create policy revoked_sessions_insert_own on revoked_sessions for insert with check (
  society_id=app_society_id() and user_id=app_user_id()
);
revoke all on revoked_sessions from beamline_app;
grant select,insert on revoked_sessions to beamline_app;
