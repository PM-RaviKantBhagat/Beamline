-- beamline Phase 1 — demo reference data domains
-- Tenant tables have fail-closed RLS; document visibility is enforced before retrieval.
create table if not exists vendors (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  user_id uuid references users(id) on delete set null,
  name text not null,
  category text not null,
  email text,
  status text not null check (status in ('active','inactive','blocked')),
  created_at timestamptz not null default now(),
  unique (society_id,name)
);
create table if not exists assets (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  asset_code text not null,
  name text not null,
  category text not null,
  location text not null,
  status text not null check (status in ('operational','maintenance','out_of_service')),
  created_at timestamptz not null default now(),
  unique (society_id,asset_code)
);
create table if not exists knowledge_documents (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  title text not null,
  source_type text not null check (source_type in ('bylaw','policy','minutes','manual','notice','other')),
  visibility text not null check (visibility in ('all_residents','owners','committee','staff','vendor')),
  version integer not null default 1 check (version > 0),
  effective_from date,
  superseded_at timestamptz,
  content text not null,
  created_by uuid references users(id),
  created_at timestamptz not null default now(),
  unique (society_id,title,version)
);
create table if not exists document_chunks (
  id uuid primary key default gen_random_uuid(),
  society_id uuid not null references societies(id) on delete restrict,
  document_id uuid not null references knowledge_documents(id) on delete cascade,
  chunk_index integer not null,
  content text not null,
  search_vector tsvector generated always as (to_tsvector('english', content)) stored,
  embedding vector(1536),
  created_at timestamptz not null default now(),
  unique (document_id,chunk_index)
);
create index if not exists knowledge_docs_society_idx on knowledge_documents(society_id,visibility);
create index if not exists document_chunks_search_idx on document_chunks using gin(search_vector);

alter table vendors enable row level security;
alter table vendors force row level security;
drop policy if exists vendors_read_scope on vendors;
create policy vendors_read_scope on vendors for select using (
  society_id=app_society_id() and (app_role() in ('manager','secretary','treasurer','president') or user_id=app_user_id())
);
drop policy if exists vendors_write_scope on vendors;
create policy vendors_write_scope on vendors for all using (
  society_id=app_society_id() and app_role() in ('manager','secretary','president')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president'));

alter table assets enable row level security;
alter table assets force row level security;
drop policy if exists assets_read_scope on assets;
create policy assets_read_scope on assets for select using (society_id=app_society_id());
drop policy if exists assets_write_scope on assets;
create policy assets_write_scope on assets for all using (
  society_id=app_society_id() and app_role() in ('manager','secretary','president')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president'));

alter table knowledge_documents enable row level security;
alter table knowledge_documents force row level security;
drop policy if exists knowledge_visibility_scope on knowledge_documents;
create policy knowledge_visibility_scope on knowledge_documents for select using (
  society_id=app_society_id() and (
    visibility='all_residents'
    or (visibility='owners' and app_role() in ('owner','manager','secretary','treasurer','president'))
    or (visibility='committee' and app_role() in ('manager','secretary','treasurer','president'))
    or (visibility='staff' and app_role() in ('direct_staff','security_head','manager','secretary','president'))
    or (visibility='vendor' and app_role()='vendor')
  )
);
drop policy if exists knowledge_write_scope on knowledge_documents;
create policy knowledge_write_scope on knowledge_documents for all using (
  society_id=app_society_id() and app_role() in ('manager','secretary','president')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president'));

alter table document_chunks enable row level security;
alter table document_chunks force row level security;
drop policy if exists document_chunk_visibility_scope on document_chunks;
create policy document_chunk_visibility_scope on document_chunks for select using (
  society_id=app_society_id() and exists (
    select 1 from knowledge_documents d
    where d.id=document_chunks.document_id and d.society_id=app_society_id()
  )
);
drop policy if exists document_chunk_write_scope on document_chunks;
create policy document_chunk_write_scope on document_chunks for all using (
  society_id=app_society_id() and app_role() in ('manager','secretary','president')
) with check (society_id=app_society_id() and app_role() in ('manager','secretary','president'));

grant select, insert, update, delete on vendors, assets, knowledge_documents, document_chunks to beamline_app;
grant select on vendors, assets, knowledge_documents, document_chunks to beamline_auth;
alter default privileges in schema public grant select, insert, update, delete on tables to beamline_app;
