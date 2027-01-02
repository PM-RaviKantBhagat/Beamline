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

## Phase 2 upload controls
- Ticket evidence and voice recordings use a storage adapter with local-volume and S3-compatible backends. Configure a private bucket, block public access, keep credentials server-side and set a retention/lifecycle policy before using S3 in production.
- Upload MIME declarations are checked against file signatures. In production (`APP_ENV=production`) ClamAV scanning is required by default. When configured, uploads are streamed through INSTREAM before persistence; scanner absence or failure rejects new uploads with HTTP 503, and malware detections return HTTP 422. An explicit override must be reviewed and recorded as a security exception.
- Binary objects can use a private S3-compatible bucket with server-side encryption. Public bucket access must remain blocked; credentials are server-only. Download responses use private no-store cache headers, RFC 5987 filenames and `X-Content-Type-Options: nosniff`. API routes are excluded from service-worker caching.
- Voice audio is sent to the configured transcription provider only when the resident explicitly opts in for that upload. The consent timestamp is persisted. Transcripts are untrusted drafts and require human review before ticket creation.
- Offline complaint drafts are stored in browser IndexedDB without encryption at rest. The app restores only a local-only complaint workspace from tab-scoped session metadata while offline; the cached role never authorizes server API requests. Avoid using offline drafts on shared or untrusted devices.
- Binary retention is opt-in and configured with explicit whole-day values. Expiry removes file content but retains upload metadata and a retention event; NULL deadlines are never purged.

## Current gaps
- Provider infrastructure is not provisioned by this repository: production S3 bucket/credentials, ClamAV daemon, OpenAI API key, external alerting and orchestration-level remediation must be configured and tested.
- Voice transcription integration is present but has not been validated against production audio, India-specific languages/accents or an actual provider account. Human review remains mandatory.
- Offline queue is implemented for complaint drafts only. No offline access to tickets, resident data, file uploads/downloads or other mutations is supported; local draft encryption and cross-device sync are not implemented.
- Continue security review, dependency/secret scanning, rate limiting and CSRF review, storage lifecycle/restore drills, and comprehensive domain RLS tests before release. Rotate all local bootstrap passwords for any shared environment.
