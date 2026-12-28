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
