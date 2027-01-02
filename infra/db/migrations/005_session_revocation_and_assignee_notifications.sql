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

-- Assigned staff and vendors may notify the reporter of the ticket they are working on, and nobody else.
-- Without this, every work-order response by an assignee is rejected by the manager-only insert policy.
drop policy if exists notifications_assignee_insert on notifications;
create policy notifications_assignee_insert on notifications for insert with check (
  society_id=app_society_id() and app_role() in ('direct_staff','vendor')
  and exists (
    select 1 from tickets t left join work_orders w on w.ticket_id=t.id
    where t.reporter_user_id=notifications.recipient_user_id
      and ((notifications.entity_type='ticket' and t.id=notifications.entity_id
            and (t.assignee_user_id=app_user_id()
                 or exists(select 1 from vendors v where v.id=t.vendor_id and v.user_id=app_user_id())))
        or (notifications.entity_type='work_order' and w.id=notifications.entity_id
            and (w.assignee_user_id=app_user_id()
                 or exists(select 1 from vendors v where v.id=w.vendor_id and v.user_id=app_user_id()))))
  )
);
