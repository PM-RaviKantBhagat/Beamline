-- Voice-intake owners can save their transcript and link it to their own ticket only.
drop policy if exists voice_intakes_update_scope on voice_intakes;
create policy voice_intakes_update_scope on voice_intakes for update using (
 society_id=app_society_id() and (
  app_role() in ('manager','secretary','president','security_head')
  or submitted_by=app_user_id()
 )
) with check (
 society_id=app_society_id() and (
  app_role() in ('manager','secretary','president','security_head')
  or (
    submitted_by=app_user_id() and
    (ticket_id is null or exists (
      select 1 from tickets t where t.id=voice_intakes.ticket_id
        and t.reporter_user_id=app_user_id()
    ))
  )
 )
);
