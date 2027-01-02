-- Execute after migration and synthetic seed on a disposable database.
-- Verifies society isolation, resident flat isolation and tenant-to-owner membership denial.
\set ON_ERROR_STOP on
begin;

insert into societies (name,slug,timezone,status,demo_mode)
values ('Isolation Fixture','isolation-fixture','Asia/Kolkata','active',true)
on conflict (slug) do nothing;

-- Resolve identities while running as the migration owner.
select set_config('test.society_one', (select id::text from societies where slug='greenwood-residency'), true);
select set_config('test.society_two', (select id::text from societies where slug='isolation-fixture'), true);
select set_config('test.owner_id', (select id::text from users where email='resident@greenwood.demo'), true);
select set_config('test.other_user_id', (select id::text from users where email='tenant@greenwood.demo'), true);
select set_config('test.vendor_one_id', (select id::text from users where email='vendor@greenwood.demo'), true);
select set_config('test.vendor_two_id', (select id::text from users where email='vendor2@greenwood.demo'), true);
select set_config('test.own_flat_id', (
  select flat_id::text from memberships
  where user_id=(select id from users where email='resident@greenwood.demo')
    and society_id=(select id from societies where slug='greenwood-residency') and role='owner'
), true);
select set_config('test.other_flat_id', (
  select f.id::text from flats f join floors fl on fl.id=f.floor_id join towers t on t.id=fl.tower_id
  where t.society_id=(select id from societies where slug='greenwood-residency') and f.flat_number='A-102'
), true);

select set_config('app.user_id', current_setting('test.owner_id'), true);
select set_config('app.society_id', current_setting('test.society_one'), true);
select set_config('app.role', 'owner', true);
select set_config('app.flat_id', current_setting('test.own_flat_id'), true);

-- Seed one policy per society before switching to the RLS-enforced runtime role.
insert into society_sla_policies(society_id) values
  (current_setting('test.society_one')::uuid),
  (current_setting('test.society_two')::uuid)
on conflict (society_id) do nothing;

set local role beamline_app;

do $test$
declare own_count integer; cross_society_count integer; cross_flat_count integer; other_membership_count integer; committee_doc_count integer; vendor_count integer; other_vendor_count integer;
begin
  perform set_config('app.user_id', '', true);
  perform set_config('app.society_id', '', true);
  perform set_config('app.role', '', true);
  perform set_config('app.flat_id', '', true);
  select count(*) into own_count from flats;
  if own_count <> 0 then raise exception 'Missing tenant context exposed % flats', own_count; end if;

  perform set_config('app.user_id', current_setting('test.owner_id'), true);
  perform set_config('app.society_id', current_setting('test.society_one'), true);
  perform set_config('app.role', 'owner', true);
  perform set_config('app.flat_id', current_setting('test.own_flat_id'), true);
  select count(*) into own_count from society_sla_policies;
  if own_count <> 1 then raise exception 'Resident should read exactly own society SLA policy, got %', own_count; end if;
  select count(*) into own_count from society_sla_policies where society_id=current_setting('test.society_two')::uuid;
  if own_count <> 0 then raise exception 'Resident can read another society SLA policy'; end if;
  select count(*) into own_count from flats;
  if own_count <> 1 then raise exception 'Expected exactly one resident flat, got %', own_count; end if;
  select count(*) into cross_society_count from flats where society_id=current_setting('test.society_two')::uuid;
  if cross_society_count <> 0 then raise exception 'Cross-society access leaked % rows', cross_society_count; end if;
  select count(*) into cross_flat_count from flats where id=current_setting('test.other_flat_id')::uuid;
  if cross_flat_count <> 0 then raise exception 'Cross-flat access leaked a different flat'; end if;
  select count(*) into other_membership_count from memberships where user_id=current_setting('test.other_user_id')::uuid;
  if other_membership_count <> 0 then raise exception 'Tenant-to-owner membership access leaked % rows', other_membership_count; end if;
  -- Residents may read only their own society SLA policy.
  if (exists (select 1 from society_sla_policies where society_id=current_setting('test.society_two')::uuid)) then
    raise exception 'Resident can read another society SLA policy';
  end if;
  select count(*) into committee_doc_count from knowledge_documents where visibility='committee';
  if committee_doc_count <> 0 then raise exception 'Resident can read committee-only documents'; end if;

  perform set_config('app.user_id', current_setting('test.vendor_one_id'), true);
  perform set_config('app.role', 'vendor', true);
  perform set_config('app.flat_id', '', true);
  select count(*) into vendor_count from vendors;
  if vendor_count <> 1 then raise exception 'Vendor should see only its own vendor record, got %', vendor_count; end if;
  select count(*) into other_vendor_count from vendors where user_id=current_setting('test.vendor_two_id')::uuid;
  if other_vendor_count <> 0 then raise exception 'Vendor-to-vendor access leaked % rows', other_vendor_count; end if;
end $test$;

rollback;
