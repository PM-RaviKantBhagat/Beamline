-- Idempotent weekday normalization: translate the legacy Sunday=0 mapping once.
create table if not exists beamline_migration_state (
  migration_key text primary key,
  applied_at timestamptz not null default now()
);
do $migration$
begin
  if not exists (select 1 from beamline_migration_state
                 where migration_key = '005_sla_weekday_normalization') then
    update society_sla_policies
    set business_days = coalesce((
      select array_agg(((day_value + 6) % 7) order by ordinal)
      from unnest(business_days) with ordinality as days(day_value, ordinal)
    ), '{}');
    alter table society_sla_policies
      alter column business_days set default array[0,1,2,3,4,5];
    insert into beamline_migration_state(migration_key)
    values ('005_sla_weekday_normalization');
  end if;
end
$migration$;
