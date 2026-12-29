-- beamline Phase 2 — core operations
create table if not exists tickets (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  ticket_number bigint generated always as identity,
  flat_id uuid,
  reporter_user_id uuid not null references users(id),
  assignee_user_id uuid references users(id),
  vendor_id uuid references vendors(id),
  category text not null,
  title text not null,
  description text not null,
  location_scope text not null default 'flat' check (location_scope in ('flat','common_area')),
  location_label text,
  priority text not null default 'P2' check (priority in ('P0','P1','P2','P3')),
  status text not null default 'new' check (status in ('new','triaged','assigned','scheduled','acknowledged','in_progress','waiting_for_parts','waiting_for_resident','waiting_for_approval','resolved_pending_confirmation','closed','reopened','cancelled')),
  source_channel text not null default 'resident_portal' check (source_channel in ('resident_portal','manager_entry','voice','whatsapp_import','vendor_portal')),
  response_due_at timestamptz,
  resolution_due_at timestamptz,
  expected_completion_at timestamptz,
  next_update_at timestamptz,
  resolution_notes text,
  resident_visible_update text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  closed_at timestamptz,
  unique (society_id,ticket_number),
  foreign key (flat_id,society_id) references flats(id,society_id)
);
create index if not exists tickets_society_status_idx on tickets(society_id,status,priority,created_at desc);
create index if not exists tickets_flat_idx on tickets(society_id,flat_id,created_at desc);
create table if not exists ticket_events (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id),
  ticket_id uuid not null references tickets(id) on delete cascade,
  actor_user_id uuid not null references users(id),
  event_type text not null,
  from_status text,
  to_status text,
  message text,
  visibility text not null default 'internal' check (visibility in ('resident','internal','committee')),
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists ticket_events_ticket_idx on ticket_events(ticket_id,created_at);
create table if not exists tasks (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id),
  title text not null,
  description text,
  priority text not null default 'P2' check (priority in ('P0','P1','P2','P3')),
  status text not null default 'open' check (status in ('open','in_progress','blocked','completed','cancelled')),
  assigned_to uuid references users(id),
  created_by uuid not null references users(id),
  starts_at timestamptz,
  due_at timestamptz,
  estimated_minutes integer check (estimated_minutes is null or estimated_minutes > 0),
  time_block text,
  completed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists tasks_society_due_idx on tasks(society_id,status,due_at);
create table if not exists work_orders (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id),
  ticket_id uuid references tickets(id),
  vendor_id uuid references vendors(id),
  assignee_user_id uuid references users(id),
  created_by uuid not null references users(id),
  instructions text not null,
  status text not null default 'offered' check (status in ('offered','acknowledged','declined','in_progress','blocked','completed','verified','cancelled')),
  eta_at timestamptz,
  due_at timestamptz,
  decline_reason text,
  completion_notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists work_orders_assignee_idx on work_orders(society_id,assignee_user_id,status);
create table if not exists notifications (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id),
  recipient_user_id uuid not null references users(id),
  title text not null,
  body text not null,
  category text not null,
  entity_type text,
  entity_id uuid,
  read_at timestamptz,
  created_at timestamptz not null default now()
);
create table if not exists activity_events (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id),
  actor_user_id uuid references users(id),
  entity_type text not null,
  entity_id uuid not null,
  action text not null,
  summary text not null,
  visibility text not null default 'internal' check (visibility in ('resident','internal','committee')),
  created_at timestamptz not null default now()
);
create index if not exists activity_society_created_idx on activity_events(society_id,created_at desc);

do $$
declare tbl text;
begin
 foreach tbl in array array['tickets','ticket_events','tasks','work_orders','notifications','activity_events'] loop
  execute format('alter table %I enable row level security',tbl);
  execute format('alter table %I force row level security',tbl);
 end loop;
end $$;

drop policy if exists tickets_read_scope on tickets;
create policy tickets_read_scope on tickets for select using (
 society_id=app_society_id() and (
  app_role() in ('manager','secretary','president','security_head')
  or (app_role()='treasurer' and priority in ('P0','P1'))
  or (reporter_user_id=app_user_id() or flat_id=app_flat_id())
  or (app_role()='vendor' and exists(select 1 from vendors v where v.id=tickets.vendor_id and v.user_id=app_user_id()))
  or (assignee_user_id=app_user_id())
 )
);
drop policy if exists tickets_insert_scope on tickets;
create policy tickets_insert_scope on tickets for insert with check (
 society_id=app_society_id() and reporter_user_id=app_user_id()
 and (app_role() in ('owner','tenant','manager','secretary','president','security_head'))
 and (app_role() in ('manager','secretary','president','security_head') or flat_id=app_flat_id())
);
drop policy if exists tickets_update_scope on tickets;
create policy tickets_update_scope on tickets for update using (
 society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head'));

drop policy if exists ticket_events_read_scope on ticket_events;
create policy ticket_events_read_scope on ticket_events for select using (
 society_id=app_society_id() and exists(select 1 from tickets t where t.id=ticket_events.ticket_id)
 and (visibility='resident' or app_role() in ('manager','secretary','president','security_head'))
);
drop policy if exists ticket_events_insert_scope on ticket_events;
create policy ticket_events_insert_scope on ticket_events for insert with check (
 society_id=app_society_id() and actor_user_id=app_user_id()
 and exists(select 1 from tickets t where t.id=ticket_events.ticket_id)
);
drop policy if exists tasks_read_scope on tasks;
create policy tasks_read_scope on tasks for select using (
 society_id=app_society_id() and (app_role() in ('manager','secretary','president','security_head') or assigned_to=app_user_id())
);
drop policy if exists tasks_write_scope on tasks;
create policy tasks_write_scope on tasks for all using (
 society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president','security_head'));
drop policy if exists work_orders_read_scope on work_orders;
create policy work_orders_read_scope on work_orders for select using (
 society_id=app_society_id() and (
  app_role() in ('manager','secretary','president','security_head')
  or assignee_user_id=app_user_id()
  or exists(select 1 from vendors v where v.id=work_orders.vendor_id and v.user_id=app_user_id())
 )
);
drop policy if exists work_orders_insert_scope on work_orders;
create policy work_orders_insert_scope on work_orders for insert with check (
 society_id=app_society_id() and created_by=app_user_id()
 and app_role() in ('manager','secretary','president','security_head')
);
drop policy if exists work_orders_update_scope on work_orders;
create policy work_orders_update_scope on work_orders for update using (
 society_id=app_society_id() and (
  app_role() in ('manager','secretary','president','security_head') or assignee_user_id=app_user_id()
  or exists(select 1 from vendors v where v.id=work_orders.vendor_id and v.user_id=app_user_id())
 )
) with check (society_id=app_society_id());
drop policy if exists notifications_read_scope on notifications;
create policy notifications_read_scope on notifications for select using (society_id=app_society_id() and recipient_user_id=app_user_id());
drop policy if exists notifications_update_scope on notifications;
create policy notifications_update_scope on notifications for update using (society_id=app_society_id() and recipient_user_id=app_user_id()) with check (society_id=app_society_id() and recipient_user_id=app_user_id());
drop policy if exists activity_read_scope on activity_events;
create policy activity_read_scope on activity_events for select using (
 society_id=app_society_id() and (visibility='resident' or app_role() in ('manager','secretary','president','security_head'))
);
drop policy if exists activity_insert_scope on activity_events;
create policy activity_insert_scope on activity_events for insert with check (society_id=app_society_id() and actor_user_id=app_user_id());

grant select,insert,update,delete on tickets,ticket_events,tasks,work_orders,notifications,activity_events to beamline_app;

-- Assignees can update their own ticket/work-order progress; residents can reopen their own ticket.
drop policy if exists tickets_assignee_update on tickets;
create policy tickets_assignee_update on tickets for update using (
 society_id=app_society_id() and (
  assignee_user_id=app_user_id()
  or (app_role()='vendor' and exists(select 1 from vendors v where v.id=tickets.vendor_id and v.user_id=app_user_id()))
  or ((reporter_user_id=app_user_id() or flat_id=app_flat_id()) and app_role() in ('owner','tenant'))
 )
) with check (society_id=app_society_id());
drop policy if exists tasks_assignee_update on tasks;
create policy tasks_assignee_update on tasks for update using (
 society_id=app_society_id() and assigned_to=app_user_id()
) with check (society_id=app_society_id() and assigned_to=app_user_id());
drop policy if exists activity_read_scope on activity_events;
create policy activity_read_scope on activity_events for select using (
 society_id=app_society_id() and (
  app_role() in ('manager','secretary','president','security_head')
  or (visibility='resident' and entity_type='ticket' and exists(
    select 1 from tickets t where t.id=activity_events.entity_id
      and (t.reporter_user_id=app_user_id() or t.flat_id=app_flat_id())
  ))
 )
);

drop policy if exists notifications_insert_scope on notifications;
create policy notifications_insert_scope on notifications for insert with check (
 society_id=app_society_id() and app_user_id() is not null
 and app_role() in ('manager','secretary','president','security_head')
);
