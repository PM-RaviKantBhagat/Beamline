-- Permit the API to claim, replay and complete a user's own idempotent request.
drop policy if exists idempotency_insert_own on idempotency_keys;
create policy idempotency_insert_own on idempotency_keys
  for insert with check (society_id=app_society_id() and actor_user_id=app_user_id());

drop policy if exists idempotency_update_own on idempotency_keys;
create policy idempotency_update_own on idempotency_keys
  for update using (society_id=app_society_id() and actor_user_id=app_user_id())
  with check (society_id=app_society_id() and actor_user_id=app_user_id());

grant select,insert,update on idempotency_keys to beamline_app;
