-- Residents can read their society's SLA policy; writes remain manager-only.
drop policy if exists society_sla_policy_resident_read on society_sla_policies;
create policy society_sla_policy_resident_read on society_sla_policies
for select using (society_id = app_society_id());
