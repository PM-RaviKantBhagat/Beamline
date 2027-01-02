# beamline

**Housing society operations, intelligently managed.**

beamline is a complete operating system for residential housing societies. The full product scope includes command-centre operations, tickets and tasks, maintenance, vendors, workforce, finance, governance, communications, resident experience and permission-aware AI.

## Authoritative product sources
- Master PRD v4.0 — complete product scope, workflows, data model, security, API, AI boundaries, roadmap and acceptance criteria.
- UI/UX Handoff Guide — design tokens, route mapping, screen overrides and phased implementation instructions.
- Engineering guardrails: `CLAUDE.md`.
- Route and design specification: `docs/UI_SPEC.md`.
- Requirement map: `docs/PRD_TRACEABILITY.md`.
- Live delivery status: `BUILD_STATUS.md`.

## Stack
- Frontend: React, TypeScript, Vite, Tailwind CSS.
- API: FastAPI, Python 3.12+, SQLAlchemy.
- Database: PostgreSQL 16 + pgvector + PostgreSQL full-text search.
- Architecture: modular monolith; provider adapters for external AI, messaging and storage.

## Local development

### 1. Start PostgreSQL
```bash
docker compose up -d db
```

### 2. Bootstrap roles and apply migrations
```bash
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/bootstrap/001_roles.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/001_platform_foundation.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/002_phase1_reference_domains.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/003_phase2_core_operations.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/004_phase2_sla_escalations.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/005_session_revocation_and_assignee_notifications.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/005_sla_weekday_normalization.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/006_resident_sla_policy_read.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/007_ticket_attachments.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/008_voice_intake.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/009_voice_intake_owner_updates.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/010_incident_grouping.sql
docker compose exec -T db psql -U beamline_owner -d beamline -v ON_ERROR_STOP=1 < infra/db/migrations/011_voice_conversion_claim.sql
```

### 3. Start the API and seed demo data
```bash
cd apps/api
python -m venv .venv
# Activate the virtual environment, then:
pip install -r requirements.txt
# Configure DATABASE_URL, AUTH_DATABASE_URL, SEED_DATABASE_URL and JWT_SECRET.
python -m app.demo_seed
uvicorn app.main:app --reload
```

### 4. Start the frontend
From the repository root:
```bash
npm install
npm run dev
```

Frontend: `http://localhost:5173`; API health: `http://localhost:8000/health`; OpenAPI: `http://localhost:8000/api/v1/openapi.json`.

### Automatic SLA worker
The `sla-worker` Compose service evaluates overdue tickets independently of the API every 60 seconds by default. Start it with `docker compose up -d sla-worker`. Configure `SLA_WORKER_INTERVAL_SECONDS` to change the polling interval (minimum 15 seconds). The worker discovers active societies using the read-only `beamline_auth` connection (`AUTH_DATABASE_URL`), then performs ticket reads and escalation writes through the RLS-enforced `beamline_app` connection with society-scoped manager context. The manual `POST /api/v1/operations/sla/evaluate` endpoint remains available.

### Ticket attachments and evidence
Residents and authorized society operators can attach JPEG, PNG, WebP, PDF or plain-text evidence to a ticket. The ticket detail screen supports uploading and listing evidence, with authenticated downloads. The API enforces a 10 MB per-file limit, generates opaque storage keys, records SHA-256 checksums and scopes attachment metadata through ticket-level RLS. Local Compose uses a persistent named volume at `/data/beamline/attachments`; set `BEAMLINE_ATTACHMENT_DIR` to change the API storage directory. This filesystem adapter is for local/self-hosted development and a single API storage volume; production multi-replica deployments still need a shared object-storage adapter, malware scanning and retention controls. Voice intake accepts audio recordings up to 25 MB and provides a transcript-review step before converting the recording into a ticket with source channel `voice`. Automatic speech recognition is not yet configured; the transcript is currently entered or reviewed manually. Audio uploads are checked against common container/frame signatures, and voice-to-ticket conversion uses a database claim to reject concurrent duplicate submissions. Managers can review repeat-ticket suggestions, group tickets into incidents and inspect linked-ticket detail; incident status changes are recorded in each linked ticket's internal timeline.

## Database security roles
- `beamline_app`: runtime role; does not bypass RLS and is not a table owner.
- `beamline_auth`: backend-only identity lookup role, restricted to the identity tables required for login and membership revalidation. Never expose its connection string to the browser.
- `beamline_owner`: local migration/seed owner. Never use the local bootstrap password outside an isolated development environment.

The local passwords in `docker-compose.yml` and `infra/db/bootstrap/001_roles.sql` are development-only. Rotate them and use a secret manager for any shared environment.

## Demo data
The demo tenant is **Greenwood Residency** with synthetic data only: two towers, 50 flats, six assets, three vendors, three knowledge documents and seven synthetic identities. The seed also includes synthetic WhatsApp and bank-statement CSV fixtures. All seeded accounts use the local demo password `GreenwoodDemo!2026`; never deploy these credentials publicly.

## Validation
CI runs frontend typecheck/build, Python unit tests, PostgreSQL migrations, deterministic seed and RLS smoke checks. See `BUILD_STATUS.md` for current evidence and outstanding gaps. A feature or phase is not complete until its actual acceptance tests pass.
