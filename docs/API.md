# beamline API conventions

Base path: `/api/v1`. OpenAPI is served at `/api/v1/openapi.json`.

## Current endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/ready` | Database readiness |
| POST | `/api/v1/auth/login` | Authenticate with email, password and selected role |
| GET | `/api/v1/auth/me` | Revalidate current identity and membership |
| GET | `/api/v1/context` | Return verified tenant context |
| GET | `/api/v1/society/overview` | Return RLS-scoped society hierarchy counts |

## Conventions for future domain APIs
- JSON envelope: `data`, optional `meta`, and `error { code, message, details }`.
- Mutations use HTTP semantics and stable error codes. Invalid state transitions return 422.
- Use cursor pagination, explicit filtering/sorting and request IDs.
- Financial, import, broadcast and approval mutations require `Idempotency-Key`.
- Never accept society, role or flat IDs in request bodies as authorization authority.
- Keep generated OpenAPI synchronized with implementation.
