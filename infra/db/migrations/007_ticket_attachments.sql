-- beamline Phase 2 — ticket attachments and evidence
create table if not exists ticket_attachments (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  ticket_id uuid not null references tickets(id) on delete cascade,
  uploaded_by uuid not null references users(id) on delete restrict,
  original_filename text not null,
  content_type text not null,
  byte_size bigint not null check (byte_size > 0 and byte_size <= 10485760),
  sha256_hex char(64) not null,
  storage_key text not null unique,
  created_at timestamptz not null default now()
);
create index if not exists ticket_attachments_ticket_idx on ticket_attachments(society_id,ticket_id,created_at);
alter table ticket_attachments enable row level security;
alter table ticket_attachments force row level security;
drop policy if exists ticket_attachments_read_scope on ticket_attachments;
create policy ticket_attachments_read_scope on ticket_attachments for select using (
 society_id=app_society_id() and exists (
  select 1 from tickets t where t.id=ticket_attachments.ticket_id
 )
);
drop policy if exists ticket_attachments_insert_scope on ticket_attachments;
create policy ticket_attachments_insert_scope on ticket_attachments for insert with check (
 society_id=app_society_id() and uploaded_by=app_user_id()
 and exists (select 1 from tickets t where t.id=ticket_attachments.ticket_id)
);
grant select,insert on ticket_attachments to beamline_app;
