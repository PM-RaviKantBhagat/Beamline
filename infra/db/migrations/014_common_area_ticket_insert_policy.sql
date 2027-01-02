-- Allow resident common-area tickets without associating them with a private flat.
drop policy if exists tickets_insert_scope on tickets;
create policy tickets_insert_scope on tickets for insert with check (
  society_id=app_society_id()
  and reporter_user_id=app_user_id()
  and app_role() in ('owner','tenant','manager','secretary','president','security_head')
  and (
    app_role() in ('manager','secretary','president','security_head')
    or (location_scope='common_area' and flat_id is null)
    or (location_scope='flat' and flat_id=app_flat_id())
  )
);
