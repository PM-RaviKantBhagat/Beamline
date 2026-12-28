# beamline API

## Local development
1. From repository root, run `docker compose up -d db`.
2. Apply `infra/db/migrations/001_platform_foundation.sql` using the database owner connection.
3. From `apps/api`, create a Python 3.12 virtual environment and install `requirements.txt`.
4. Set `DATABASE_URL` to the non-owner `beamline_app` role and `AUTH_DATABASE_URL` to the backend-only `beamline_auth` role.
5. Run `python -m app.demo_seed`, then `uvicorn app.main:app --reload`.

The local bootstrap role passwords are for local development only. Replace them and use a secret manager outside local development. Never expose AUTH_DATABASE_URL to the web client.

## Endpoints
- `GET /health` — liveness
- `GET /ready` — database readiness
- `POST /api/v1/auth/login` — demo login; accepts email, password and explicit role
- `GET /api/v1/auth/me` — current identity and membership revalidation
- `GET /api/v1/context` — verified tenant context
- `GET /api/v1/society/overview` — RLS-scoped society counts

OpenAPI: `/api/v1/openapi.json`.
