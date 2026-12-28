# beamline architecture

## Shape
beamline is a modular monolith with a React PWA and a FastAPI API. PostgreSQL is the source of truth. Domain modules are separated by service boundaries; background processing and external providers are adapters, not dependencies of the core domain.

## Runtime components
- `src/`: React/TypeScript client, routing, session-aware API client and responsive shell.
- `apps/api/app/`: FastAPI entrypoint, configuration, database sessions, authentication, request context and domain services.
- `infra/db/migrations/`: ordered PostgreSQL migrations; never mutate production schema manually.
- `infra/db/seed/`: deterministic synthetic demo data and import fixtures.
- `tests/` and `infra/db/tests/`: unit and PostgreSQL integration/security checks.

## Trust boundaries
The browser is untrusted. It sends a credential and user intent; it does not choose an authoritative society, role or flat. The API validates identity/membership and sets transaction-local context. PostgreSQL RLS enforces tenant and flat boundaries. The auth lookup connection is backend-only and is not used for operational queries.

## Data flow
1. User authenticates against the identity store.
2. API issues a short-lived signed access token containing subject and selected membership context.
3. Each protected request validates the token and sets transaction-local RLS context on the runtime DB session.
4. PostgreSQL filters tenant rows. Domain services validate workflow transitions and write audit events transactionally.
5. Future AI retrieval filters document visibility before retrieval/generation; actions remain drafts until human confirmation.
