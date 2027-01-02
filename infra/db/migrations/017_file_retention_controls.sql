-- Configurable retention for private evidence and voice binaries.
-- retention_until remains NULL unless the deployment explicitly sets a policy.
alter table ticket_attachments
  add column if not exists retention_until timestamptz,
  add column if not exists content_deleted_at timestamptz;

alter table voice_intakes
  add column if not exists retention_until timestamptz,
  add column if not exists content_deleted_at timestamptz;

create index if not exists ticket_attachments_retention_idx
  on ticket_attachments(society_id,retention_until)
  where retention_until is not null and content_deleted_at is null;

create index if not exists voice_intakes_retention_idx
  on voice_intakes(society_id,retention_until)
  where retention_until is not null and content_deleted_at is null;

drop policy if exists ticket_attachments_retention_update on ticket_attachments;
create policy ticket_attachments_retention_update on ticket_attachments
  for update using (
    society_id=app_society_id()
    and app_role() in ('manager','secretary','president','security_head')
  )
  with check (
    society_id=app_society_id()
    and app_role() in ('manager','secretary','president','security_head')
  );
grant update on ticket_attachments to beamline_app;

create table if not exists file_retention_events (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  file_kind text not null check (file_kind in ('ticket_attachment','voice_recording')),
  file_id uuid not null,
  retention_until timestamptz not null,
  content_deleted_at timestamptz not null default now(),
  worker_name text not null default 'beamline-retention-worker',
  created_at timestamptz not null default now()
);
create index if not exists file_retention_events_society_created_idx
  on file_retention_events(society_id,created_at desc);

alter table file_retention_events enable row level security;
alter table file_retention_events force row level security;

drop policy if exists file_retention_events_read_manager on file_retention_events;
create policy file_retention_events_read_manager on file_retention_events
  for select using (
    society_id=app_society_id()
    and app_role() in ('manager','secretary','president','security_head')
  );

drop policy if exists file_retention_events_insert_worker on file_retention_events;
create policy file_retention_events_insert_worker on file_retention_events
  for insert with check (
    society_id=app_society_id()
    and app_role() in ('manager','secretary','president','security_head')
  );

grant select,insert on file_retention_events to beamline_app;
