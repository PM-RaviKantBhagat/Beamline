# beamline operations — Phase 1

## Local startup
Follow the root README. PostgreSQL 16 with pgvector is required. Apply migrations in numeric order, then run the deterministic seed.

## Database
- Migrations are in `infra/db/migrations/`; apply them with the migration owner.
- Runtime API uses `beamline_app`, not the database owner.
- Auth lookup uses a backend-only connection. Seed owner credentials are for local development only.
- Never run destructive reset/reseed commands against a shared or production database.

## Health checks
- `GET /health`: process liveness.
- `GET /ready`: database readiness.
- API docs: `/api/v1/openapi.json`.

## Backups and release readiness
Automated backups, restore drills, monitoring, alerting, incident runbooks and deployment promotion are release-phase work. Do not represent Phase 1 as production ready until these controls are implemented and tested.

## Known operational limitations
- External messaging, AI, OCR, payment and speech providers are not yet integrated.
- The WhatsApp and bank CSV files are synthetic fixtures only; import and reconciliation workflows are not implemented.
- Demo identities and local passwords must never be used for public access.


## Phase 2 operations: SLA worker, storage and uploads

### SLA escalation worker
- Compose starts a dedicated worker with a configurable poll interval.
- The worker writes an atomic heartbeat to `SLA_WORKER_HEARTBEAT_FILE`. Each heartbeat records the latest cycle time, societies checked, tickets evaluated, escalations created and society-level failures.
- The Compose health check reports unhealthy when the heartbeat is stale or any society failed in the latest cycle. Connect the container health status and structured logs to the deployment's alerting system; Compose health checks alone do not page an operator.
- Use an orchestrator with explicit unhealthy-container remediation for shared deployments. `restart: unless-stopped` handles process exits, not an unhealthy status by itself.

### Private attachment and voice storage
- `BEAMLINE_STORAGE_BACKEND=local` stores private files under `BEAMLINE_ATTACHMENT_DIR`; Compose mounts the persistent `beamline_attachments` volume.
- Set `BEAMLINE_STORAGE_BACKEND=s3` and configure `BEAMLINE_S3_BUCKET`, optional endpoint, region, prefix, and standard AWS credentials to use shared S3-compatible object storage. Keep the bucket private, block public access, and apply lifecycle/retention and backup policies at the bucket level.
- S3 uploads request server-side encryption (AES256 by default) and private no-store cache semantics. Storage credentials remain server-side.
- Configure `CLAMAV_HOST` and optional port/timeout for a ClamAV daemon. Uploads are scanned before storage. When `APP_ENV=production`, missing or unavailable scanning fails closed (HTTP 503) by default; an explicit `BEAMLINE_REQUIRE_MALWARE_SCAN` override may change this and should be treated as a security exception. A detected threat is rejected (HTTP 422). Local development can run without a scanner.
- Configure a real scanner endpoint and private bucket before enabling shared production uploads. The repository does not provision those external services or supply their credentials.

### Evidence and voice recording retention
- Set `BEAMLINE_ATTACHMENT_RETENTION_DAYS` and/or `BEAMLINE_VOICE_RETENTION_DAYS` to whole-day values from 1 to 36500. Blank means no automatic expiry; the platform does not assume a legal retention duration for a society.
- Deadlines apply to new uploads from the time the policy is configured. Existing rows with a NULL `retention_until` are not retroactively expired.
- The `retention-worker` Compose service checks due records at the configured interval (default 24 hours). It deletes private binary content, records `content_deleted_at` and appends a `file_retention_events` row, while preserving the metadata row and ticket/voice linkage.
- Downloads for content removed by the retention worker return HTTP 410. A storage deletion failure leaves metadata unchanged and is retried on a later cycle.
- The retention worker uses the same local or S3 storage settings as the API. Its health heartbeat is local to the container; external alert delivery and remediation still require deployment monitoring/orchestration.

### Resident offline behaviour
- The service worker caches the public app shell and static assets only. It deliberately bypasses API calls, uploads and downloads so private society data is not put in the browser cache.
- Offline mode caches only the public shell and static assets; API data, uploads and downloads are never cached. An offline-only session can restore the complaint workspace using a tab-scoped session context, but it cannot authorize server requests.
- Complaint drafts are kept in IndexedDB, scoped by the last authenticated user id, retained for up to seven days and replayed with a stable `Idempotency-Key` when connectivity returns. Local browser draft storage is not encrypted at rest and should not be used on shared or untrusted devices.
- Optional recorded-file transcription uses `OPENAI_API_KEY`, `BEAMLINE_ASR_MODEL` (default `gpt-transcribe`) and the `/audio/transcriptions` endpoint. The resident must explicitly opt in on each upload; the consent timestamp is stored on the voice intake. Transcripts remain editable and must be reviewed before ticket creation. Without consent, provider credentials or a successful response, manual transcript entry remains available.
