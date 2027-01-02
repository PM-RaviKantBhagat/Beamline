-- beamline Phase 2 — voice complaint intake
create table if not exists voice_intakes (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  submitted_by uuid not null references users(id) on delete restrict,
  storage_key text not null unique,
  original_filename text not null,
  content_type text not null,
  byte_size bigint not null check (byte_size > 0 and byte_size <= 26214400),
  sha256_hex char(64) not null,
  transcript text,
  transcription_status text not null default 'pending'
    check (transcription_status in ('pending','transcribed','failed','not_required')),
  ticket_id uuid references tickets(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists voice_intakes_society_created_idx on voice_intakes(society_id,created_at desc);
alter table voice_intakes enable row level security;
alter table voice_intakes force row level security;
drop policy if exists voice_intakes_read_scope on voice_intakes;
create policy voice_intakes_read_scope on voice_intakes for select using (
 society_id=app_society_id() and (
  submitted_by=app_user_id() or app_role() in ('manager','secretary','president','security_head')
 )
);
drop policy if exists voice_intakes_insert_scope on voice_intakes;
create policy voice_intakes_insert_scope on voice_intakes for insert with check (
 society_id=app_society_id() and submitted_by=app_user_id()
 and app_role() in ('owner','tenant','manager','secretary','president','security_head')
);
drop policy if exists voice_intakes_update_scope on voice_intakes;
create policy voice_intakes_update_scope on voice_intakes for update using (
 society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head'));
grant select,insert,update on voice_intakes to beamline_app;
