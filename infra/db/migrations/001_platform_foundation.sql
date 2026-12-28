-- beamline Phase 1 — platform foundation
-- All tenant tables are protected by fail-closed RLS. Apply via migration runner, never by ad-hoc edits.
create extension if not exists pgcrypto;
create extension if not exists citext;
create extension if not exists vector;

create table if not exists societies (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  slug text not null unique,
  timezone text not null default 'Asia/Kolkata',
  status text not null check (status in ('active','suspended','archived')),
  demo_mode boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists users (
  id uuid primary key default gen_random_uuid(),
  email citext not null unique,
  display_name text not null,
  password_hash text not null,
  status text not null check (status in ('active','disabled','invited')),
  created_at timestamptz not null default now()
);

create table if not exists towers (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  name text not null,
  created_at timestamptz not null default now(),
  unique (society_id,name), unique (id,society_id)
);
create table if not exists floors (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  tower_id uuid not null,
  floor_number integer not null check (floor_number > 0),
  unique (tower_id,floor_number), unique (id,society_id),
  foreign key (tower_id,society_id) references towers(id,society_id) on delete restrict
);
create table if not exists flats (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  floor_id uuid not null,
  flat_number text not null,
  status text not null check (status in ('occupied','vacant','maintenance')),
  created_at timestamptz not null default now(),
  unique (floor_id,flat_number), unique (id,society_id),
  foreign key (floor_id,society_id) references floors(id,society_id) on delete restrict
);
create table if not exists memberships (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  user_id uuid not null references users(id) on delete restrict,
  role text not null check (role in ('manager','secretary','treasurer','president','owner','tenant','vendor','direct_staff','security_head')),
  flat_id uuid,
  status text not null check (status in ('invited','active','suspended','revoked')),
  created_at timestamptz not null default now(),
  unique (society_id,user_id,role),
  foreign key (flat_id,society_id) references flats(id,society_id) on delete restrict
);
create index if not exists memberships_user_active_idx on memberships(user_id,society_id) where status='active';

create table if not exists audit_logs (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  actor_user_id uuid references users(id) on delete set null,
  action text not null,
  entity_type text not null,
  entity_id text not null,
  request_id text,
  before_state jsonb,
  after_state jsonb,
  created_at timestamptz not null default now()
);
create table if not exists idempotency_keys (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  actor_user_id uuid not null references users(id) on delete restrict,
  idempotency_key text not null,
  request_hash text not null,
  response_status integer,
  response_body jsonb,
  created_at timestamptz not null default now(),
  unique (society_id,actor_user_id,idempotency_key)
);
-- Ledger foundation: integer paise only, immutable posted entries.
create table if not exists ledger_entries (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  fund_bucket text not null,
  account_code text not null,
  amount_paise bigint not null check (amount_paise <> 0),
  currency char(3) not null default 'INR' check (currency='INR'),
  journal_reference text not null,
  reversal_of uuid references ledger_entries(id),
  description text not null,
  created_by uuid not null references users(id),
  created_at timestamptz not null default now()
);
create index if not exists ledger_society_created_idx on ledger_entries(society_id,created_at desc);
create or replace function prevent_ledger_mutation() returns trigger language plpgsql as $$
begin raise exception 'Posted ledger entries are immutable; create a reversal entry.'; end $$;
drop trigger if exists ledger_no_update on ledger_entries;
create trigger ledger_no_update before update or delete on ledger_entries for each row execute function prevent_ledger_mutation();

-- Transaction-local identity context is set only by trusted API code after token and membership validation.
create or replace function app_user_id() returns uuid language sql stable as $$
  select nullif(current_setting('app.user_id',true),'')::uuid
$$;
create or replace function app_society_id() returns uuid language sql stable as $$
  select nullif(current_setting('app.society_id',true),'')::uuid
$$;
create or replace function app_role() returns text language sql stable as $fn$
  select nullif(current_setting('app.role',true),'')
$fn$;
create or replace function app_flat_id() returns uuid language sql stable as $fn$
  select nullif(current_setting('app.flat_id',true),'')::uuid
$fn$;

-- Fail closed: absent/invalid context resolves to no rows.
do $$
declare tbl text;
begin
  foreach tbl in array array['towers','floors','idempotency_keys'] loop
    execute format('alter table %I enable row level security',tbl);
    execute format('alter table %I force row level security',tbl);
    execute format('drop policy if exists tenant_isolation on %I',tbl);
    execute format('create policy tenant_isolation on %I for select using (society_id=app_society_id())',tbl);
  end loop;
end $$;

-- Society rows are visible only when the verified request context selects that society.
alter table societies enable row level security;
alter table societies force row level security;
drop policy if exists society_isolation on societies;
create policy society_isolation on societies for select using (id=app_society_id());

-- Users are only visible to the authenticated principal or users sharing an active society membership.
alter table users enable row level security;
alter table users force row level security;
drop policy if exists user_self_or_shared_society on users;
create policy user_self_or_shared_society on users using (
  id=app_user_id() or exists (
    select 1 from memberships mine join memberships theirs on theirs.society_id=mine.society_id
    where mine.user_id=app_user_id() and mine.status='active' and theirs.user_id=users.id and theirs.status='active'
  )
);

-- Explicitly enable RLS on all remaining tenant-owned foundation tables.
alter table flats enable row level security;
alter table flats force row level security;
alter table memberships enable row level security;
alter table memberships force row level security;
alter table audit_logs enable row level security;
alter table audit_logs force row level security;
alter table ledger_entries enable row level security;
alter table ledger_entries force row level security;

-- Flat residents can read only their own flat; authorized society administrators can read all.
drop policy if exists flat_scope on flats;
create policy flat_scope on flats for select using (
  society_id=app_society_id() and (id=app_flat_id() or app_role() in ('manager','secretary','treasurer','president'))
);

-- Membership records remain role-gated.
drop policy if exists membership_role_scope on memberships;
create policy membership_role_scope on memberships for select using (
  society_id=app_society_id() and (user_id=app_user_id() or app_role() in ('manager','secretary','treasurer','president'))
);

-- Audit rows can be inserted by scoped actors and read only by committee/manager roles.
drop policy if exists audit_insert_scope on audit_logs;
create policy audit_insert_scope on audit_logs for insert with check (society_id=app_society_id() and actor_user_id=app_user_id());
drop policy if exists audit_read_scope on audit_logs;
create policy audit_read_scope on audit_logs for select using (app_role() in ('manager','secretary','treasurer','president') and society_id=app_society_id());

-- Auth bootstrap queries must run through a dedicated least-privilege auth DB role/service path.
-- Never grant the browser direct database access or expose the service credential.


-- Explicit grants: the API role is not the schema owner. RLS remains active.
grant usage on schema public to beamline_app, beamline_auth;
grant select, insert, update, delete on all tables in schema public to beamline_app;
grant usage, select on all sequences in schema public to beamline_app;
grant select on users, memberships, societies to beamline_auth;
alter default privileges in schema public grant select, insert, update, delete on tables to beamline_app;
alter default privileges in schema public grant usage, select on sequences to beamline_app;

-- Ledger is visible to finance-authorized roles only. Entries can be inserted but never
-- updated/deleted; the immutable trigger also rejects mutation if a future grant is added.
drop policy if exists ledger_read_finance on ledger_entries;
drop policy if exists ledger_insert_finance on ledger_entries;
create policy ledger_read_finance on ledger_entries for select using (
  society_id=app_society_id() and app_role() in ('manager','secretary','treasurer','president')
);
create policy ledger_insert_finance on ledger_entries for insert with check (
  society_id=app_society_id() and app_user_id() is not null
  and app_role() in ('manager','treasurer','president')
);
-- Hierarchy changes are limited to society administrators; all active roles can read
-- their society's hierarchy. Flat-scoped resident detail is enforced in API queries.
drop policy if exists hierarchy_write_scope on towers;
drop policy if exists hierarchy_write_scope on floors;
drop policy if exists hierarchy_write_scope on flats;
create policy hierarchy_write_scope on towers for all using (
  society_id=app_society_id() and app_role() in ('manager','secretary','president')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president'));
create policy hierarchy_write_scope on floors for all using (
  society_id=app_society_id() and app_role() in ('manager','secretary','president')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president'));
create policy hierarchy_write_scope on flats for all using (
  society_id=app_society_id() and app_role() in ('manager','secretary','president')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president'));

-- Auth lookup role is backend-only and can read only identity records required for login.
grant select on users, memberships, societies to beamline_auth;
