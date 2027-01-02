-- Normalize SLA weekday storage to Python datetime.weekday(): Monday=0 ... Sunday=6.
-- The previous UI stored Sunday=0 ... Saturday=6, so translate existing rows.
update society_sla_policies
set business_days = coalesce((
  select array_agg(((day_value + 6) % 7) order by ordinal)
  from unnest(business_days) with ordinality as days(day_value, ordinal)
), '{}');

alter table society_sla_policies
  alter column business_days set default array[0,1,2,3,4,5];
