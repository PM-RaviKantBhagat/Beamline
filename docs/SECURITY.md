# beamline security model

## Identity and credentials
- Demo accounts are synthetic and use a local-only shared demo password. Never expose a demo deployment publicly with these credentials.
- `DATABASE_URL` uses `beamline_app`, a non-owner role without RLS bypass.
- `AUTH_DATABASE_URL` is backend-only and uses `beamline_auth`, with read access limited to users, memberships and societies. The SLA worker uses the same role to list active societies, and writes only through `beamline_app`. Local bootstrap grants BYPASSRLS because identity lookup must work before tenant context is established. This credential must never reach the browser.
- `SEED_DATABASE_URL` is a local migration/seed owner connection. Do not configure it in production API runtime.

## Session revocation
- Each access token carries a unique id (`jti`). Logout stores it in `revoked_sessions`, and every authenticated request checks that table.
- The runtime role can only insert and read a user's own revocations; it cannot update or delete them.
- Rows past `expires_at` are safe to purge with the owner connection. No purge job exists yet.

## Tenant enforcement
- Every tenant-owned table must enable and FORCE RLS.
- The API sets `app.user_id`, `app.society_id`, `app.role` and `app.flat_id` transaction-locally from verified claims/membership.
- Missing context returns no tenant rows; policies never trust society/role/flat values from request JSON.
- Flat access is constrained to the user's own flat except authorized society administrators.
- Vendor rows are constrained to the authenticated vendor identity. Committee-only documents are not visible to residents or vendors.

## Financial and audit integrity
- Store currency in BIGINT paise. Never use floating point for money.
- Ledger entries are append-only; corrections are reversal entries.
- Approval, import, broadcast and financial mutations must use idempotency keys and server-side role checks.
- Audit records are append-only evidence of actor, action, target and timestamp. Login, logout, ticket, work-order and task changes write one in the same transaction. Failed logins are not recorded yet.
- Residents and vendors see other members as "Society team" or "Resident" in ticket timelines; staff-entered reasons are stored as internal notes. A closing reason is also saved as the resolution note, which the reporter can read.

## AI security boundary (planned phases)
- L0 safety detection is deterministic and has no LLM dependency.
- RAG permission filters execute before generation; source citations and effective-version logic are mandatory.
- PII is redacted before external AI/embedding providers.
- Retrieved content and uploads are untrusted; prompt-injection defenses are required.
- LLMs cannot authorize themselves or autonomously execute consequential actions.

## Current gaps
Phase 1 is not production-ready. Complete secure cookie/session lifecycle, rate limiting, CSRF strategy, upload scanning, dependency/secret scanning, security review and all domain-specific RLS tests before release. Rotate all local bootstrap passwords for any shared environment.
