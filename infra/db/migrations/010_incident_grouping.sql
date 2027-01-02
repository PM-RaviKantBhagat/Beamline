-- beamline Phase 2 — repeat-issue detection and incident grouping
create extension if not exists pg_trgm;
create table if not exists incidents (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  title text not null check (length(title) between 4 and 180),
  category text not null,
  status text not null default 'open' check (status in ('open','monitoring','resolved','closed')),
  summary text,
  created_by uuid not null references users(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  closed_at timestamptz,
  unique (id,society_id)
);
create table if not exists incident_tickets (
  society_id uuid not null references societies(id) on delete restrict,
  incident_id uuid not null references incidents(id) on delete cascade,
  ticket_id uuid not null references tickets(id) on delete cascade,
  linked_by uuid not null references users(id),
  linked_at timestamptz not null default now(),
  primary key (incident_id,ticket_id),
  unique (ticket_id),
  foreign key (incident_id,society_id) references incidents(id,society_id)
);
create index if not exists incidents_society_status_idx on incidents(society_id,status,created_at desc);
create index if not exists incident_tickets_ticket_idx on incident_tickets(society_id,ticket_id);
create index if not exists tickets_title_trgm_idx on tickets using gin (title gin_trgm_ops);
alter table incidents enable row level security;
alter table incidents force row level security;
alter table incident_tickets enable row level security;
alter table incident_tickets force row level security;
drop policy if exists incidents_read_scope on incidents;
create policy incidents_read_scope on incidents for select using (
 society_id=app_society_id() and (
  app_role() in ('manager','secretary','president','security_head') or exists (
    select 1 from incident_tickets it join tickets t on t.id=it.ticket_id
    where it.incident_id=incidents.id and t.reporter_user_id=app_user_id()
  )
 )
);
drop policy if exists incidents_insert_scope on incidents;
create policy incidents_insert_scope on incidents for insert with check (
 society_id=app_society_id() and created_by=app_user_id()
 and app_role() in ('manager','secretary','president','security_head')
);
drop policy if exists incidents_update_scope on incidents;
create policy incidents_update_scope on incidents for update using (
 society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head'));
drop policy if exists incident_tickets_read_scope on incident_tickets;
create policy incident_tickets_read_scope on incident_tickets for select using (
 society_id=app_society_id() and (
  app_role() in ('manager','secretary','president','security_head') or exists (
    select 1 from tickets t where t.id=incident_tickets.ticket_id and t.reporter_user_id=app_user_id()
  )
 )
);
drop policy if exists incident_tickets_insert_scope on incident_tickets;
create policy incident_tickets_insert_scope on incident_tickets for insert with check (
 society_id=app_society_id() and linked_by=app_user_id()
 and app_role() in ('manager','secretary','president','security_head')
 and exists (select 1 from tickets t where t.id=incident_tickets.ticket_id and t.society_id=incident_tickets.society_id)
);
grant select,insert,update on incidents to beamline_app;
grant select,insert on incident_tickets to beamline_app;
