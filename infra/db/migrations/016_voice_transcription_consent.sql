-- Record explicit resident permission before forwarding a voice recording to transcription.
alter table voice_intakes
  add column if not exists transcription_consent_at timestamptz;
