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
- Configure `CLAMAV_HOST` and optional port/timeout for a ClamAV daemon. Uploads are scanned before storage. When `APP_ENV=production`, missing or unavailable scanning fails closed (HTTP 503); a detected threat is rejected (HTTP 422). Local development can run without a scanner and records that the scan was skipped only through the code path, not as a user-facing certification.
- Configure a real scanner endpoint and private bucket before enabling shared production uploads. The repository does not provision those external services or supply their credentials.

### Resident offline behaviour
- The service worker caches the public app shell and static assets only. It deliberately bypasses API calls, uploads and downloads so private society data is not put in the browser cache.
- Offline mode displays a connection warning; it is not an offline write queue. Complaint submission, authentication and server-backed updates require connectivity.
- Automatic speech recognition is not configured. Voice complaints currently use recorded audio followed by human transcript entry/review.
