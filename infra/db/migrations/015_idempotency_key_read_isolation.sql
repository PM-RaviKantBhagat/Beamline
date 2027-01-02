-- Idempotency records contain request hashes and cached responses. Keep them private
-- to the actor, even inside the same society.
drop policy if exists tenant_isolation on idempotency_keys;
drop policy if exists idempotency_read_own on idempotency_keys;
create policy idempotency_read_own on idempotency_keys
  for select using (society_id=app_society_id() and actor_user_id=app_user_id());
