-- Phase 2 SLA policy and escalation foundation.
create table if not exists society_sla_policies (
  society_id uuid primary key references societies(id) on delete cascade,
  timezone text not null default 'Asia/Kolkata',
  business_days integer[] not null default array[1,2,3,4,5,6],
  business_start time not null default '09:00',
  business_end time not null default '18:00',
  holidays date[] not null default '{}',
  response_minutes_p0 integer not null default 60,
  response_minutes_p1 integer not null default 240,
  response_minutes_p2 integer not null default 480,
  response_minutes_p3 integer not null default 1440,
  resolution_minutes_p0 integer not null default 240,
  resolution_minutes_p1 integer not null default 720,
  resolution_minutes_p2 integer not null default 1440,
  resolution_minutes_p3 integer not null default 4320,
  escalation_minutes integer not null default 30,
  updated_by uuid references users(id),
  updated_at timestamptz not null default now(),
  check (business_start < business_end),
  check (escalation_minutes between 5 and 1440)
);
create table if not exists ticket_escalations (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id),
  ticket_id uuid not null references tickets(id) on delete cascade,
  escalation_type text not null check (escalation_type in ('response_overdue','resolution_overdue')),
  due_at timestamptz not null,
  escalated_at timestamptz not null default now(),
  unique(ticket_id, escalation_type)
);
create index if not exists ticket_escalations_society_idx on ticket_escalations(society_id,escalated_at desc);
alter table society_sla_policies enable row level security;
alter table society_sla_policies force row level security;
drop policy if exists society_sla_policy_scope on society_sla_policies;
create policy society_sla_policy_scope on society_sla_policies for all
using (society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head'))
with check (society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head'));
alter table ticket_escalations enable row level security;
alter table ticket_escalations force row level security;
drop policy if exists ticket_escalations_read_scope on ticket_escalations;
create policy ticket_escalations_read_scope on ticket_escalations for select
using (society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head'));
drop policy if exists ticket_escalations_insert_scope on ticket_escalations;
create policy ticket_escalations_insert_scope on ticket_escalations for insert
with check (society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head'));
grant select,insert,update,delete on society_sla_policies,ticket_escalations to beamline_app;
