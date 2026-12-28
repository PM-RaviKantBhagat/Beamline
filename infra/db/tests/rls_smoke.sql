-- Execute after migration and synthetic seed on a disposable database.
-- Confirms fail-closed tenant isolation, resident flat isolation and tenant-to-owner denial.
\set ON_ERROR_STOP on
begin;

-- Create a second tenant fixture using the migration owner.
insert into societies (name,slug,timezone,status,demo_mode)
values ('Isolation Fixture','isolation-fixture','Asia/Kolkata','active',true)
on conflict (slug) do nothing;

do $$
declare
  society_one uuid;
  society_two uuid;
  owner_id uuid;
  other_user_id uuid;
  own_flat uuid;
  other_flat uuid;
  own_count integer;
  cross_society_count integer;
  cross_flat_count integer;
  other_membership_count integer;
begin
  select id into society_one from societies where slug='greenwood-residency';
  select id into society_two from societies where slug='isolation-fixture';
  select id into owner_id from users where email='resident@greenwood.demo';
  select id into other_user_id from users where email='tenant@greenwood.demo';
  select flat_id into own_flat from memberships where user_id=owner_id and society_id=society_one and role='owner';
  select f.id into other_flat from flats f join floors fl on fl.id=f.floor_id join towers t on t.id=fl.tower_id
    where t.society_id=society_one and f.flat_number='A-102';

  if society_one is null or society_two is null or owner_id is null or other_user_id is null or own_flat is null or other_flat is null then
    raise exception 'RLS fixture data missing; run the Greenwood demo seed first';
  end if;

  execute 'set local role beamline_app';
  perform set_config('app.user_id', owner_id::text, true);
  perform set_config('app.society_id', society_one::text, true);
  perform set_config('app.role', 'owner', true);
  perform set_config('app.flat_id', own_flat::text, true);

  select count(*) into own_count from flats;
  if own_count <> 1 then raise exception 'Expected exactly one resident flat, got %', own_count; end if;

  select count(*) into cross_society_count from flats where society_id=society_two;
  if cross_society_count <> 0 then raise exception 'Cross-society flat access leaked % rows', cross_society_count; end if;

  select count(*) into cross_flat_count from flats where id=other_flat;
  if cross_flat_count <> 0 then raise exception 'Cross-flat access leaked a different flat'; end if;

  select count(*) into other_membership_count from memberships where user_id=other_user_id;
  if other_membership_count <> 0 then raise exception 'Tenant-to-owner membership access leaked % rows', other_membership_count; end if;
end $$;

rollback;
