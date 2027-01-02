-- Per-user in-app notification preferences for Phase 2.
-- New categories default to enabled, preserving existing delivery behaviour.
create table if not exists user_notification_preferences (
  society_id uuid not null references societies(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  preferences jsonb not null default '{"ticket_updates":true,"work_order_updates":true,"sla_escalations":true}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (society_id,user_id),
  check (jsonb_typeof(preferences)='object')
);

alter table user_notification_preferences enable row level security;
alter table user_notification_preferences force row level security;

drop policy if exists notification_preferences_read_own on user_notification_preferences;
create policy notification_preferences_read_own on user_notification_preferences
  for select using (society_id=app_society_id() and user_id=app_user_id());

drop policy if exists notification_preferences_insert_own on user_notification_preferences;
create policy notification_preferences_insert_own on user_notification_preferences
  for insert with check (society_id=app_society_id() and user_id=app_user_id());

drop policy if exists notification_preferences_update_own on user_notification_preferences;
create policy notification_preferences_update_own on user_notification_preferences
  for update using (society_id=app_society_id() and user_id=app_user_id())
  with check (society_id=app_society_id() and user_id=app_user_id());

grant select,insert,update on user_notification_preferences to beamline_app;

-- Filter only in-app notification creation. Preferences are scoped to recipient + society;
-- an absent preference keeps delivery enabled so existing users do not lose alerts.
create or replace function apply_user_notification_preferences()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare preference_key text;
declare enabled text;
begin
  preference_key := case new.category
    when 'ticket' then 'ticket_updates'
    when 'work_order' then 'work_order_updates'
    when 'sla' then 'sla_escalations'
    else null
  end;
  if preference_key is null then
    return new;
  end if;

  select p.preferences ->> preference_key into enabled
  from user_notification_preferences p
  where p.society_id=new.society_id and p.user_id=new.recipient_user_id;

  if enabled = 'false' then
    return null;
  end if;
  return new;
end;
$$;

drop trigger if exists notifications_apply_preferences on notifications;
create trigger notifications_apply_preferences
before insert on notifications
for each row execute function apply_user_notification_preferences();
