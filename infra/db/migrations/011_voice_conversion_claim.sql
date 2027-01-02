-- Prevent concurrent requests from converting one voice intake into multiple tickets.
alter table voice_intakes
  add column if not exists conversion_started_at timestamptz;

create index if not exists voice_intakes_conversion_claim_idx
  on voice_intakes(conversion_started_at)
  where ticket_id is null and conversion_started_at is not null;
