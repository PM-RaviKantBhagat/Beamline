# beamline build status

Last updated: 2027-01-02

## Product scope and build discipline
- Authoritative product source: Master PRD v4.0 and UI/UX Handoff Guide (28 Dec 2026).
- Product scope remains the complete seven-phase housing society operating system. Phases sequence implementation; they do not reduce the product scope.
- Demo tenant: Greenwood Residency. All demo data is synthetic.
- UI handoff names ten PNG mockups, but the supplied handoff contained the PDF guide only. Do not claim pixel parity until the PNG assets are supplied.
- Current branch: `phase-2/core-operations`, based on `phase-1/platform-foundation`.

## Phase tracker
| Phase | Scope | Status | Exit criteria |
|---|---|---|---|
| 1 | Platform foundation | Implemented; validation passed in CI run 52287068037 | Clean setup, repeatable migrations/seed, authentication and RLS isolation |
| 2 | Core operations | In progress | Complaint-to-resolution end-to-end across resident, manager and assignee, including SLA/escalation, notifications and timeline |
| 3 | Assets & maintenance | Not started | PM scheduling, reminders, escalation and auditable history |
| 4 | Finance & workforce | Not started | Paise/ledger/idempotency/reversal/approval/reconciliation tests |
| 5 | Governance & community | Not started | Permission tests and complete governance/community workflows |
| 6 | AI & knowledge | Not started | 30-case smoke suite plus permission/citation/abstention/action-safety tests |
| 7 | Evaluation & release | Not started | 200+ evals, security/performance/accessibility, backup/restore, deployment/runbooks |

## Phase 1 evidence
- React + TypeScript + Vite app shell, responsive navigation and design tokens.
- FastAPI authentication, secure HttpOnly session cookie, membership revalidation and tenant context.
- PostgreSQL identity/hierarchy/reference domains, audit and idempotency foundations, integer-paise ledger, vendor/asset/document models.
- Forced RLS with cross-society, cross-flat, tenant-to-owner, vendor-to-vendor and committee-document isolation checks.
- Synthetic Greenwood Residency seed (2 towers, 50 flats, demo identities, vendors, assets and knowledge documents).
- CI run 52287068037 passed frontend typecheck/build, migrations, seed, migration/seed repeatability, RLS smoke tests and pytest.

## Phase 2 implementation in this branch

### Core resident-to-resolution workflow
- Resident complaint intake supports flat and common-area tickets; common-area requests do not inherit or expose the resident's flat ID.
- Manager command centre, ticket triage, priority/status transitions, staff/vendor assignment, work orders, completion verification, resident reopening, planner tasks and ticket activity timeline are implemented.
- Residents, society managers/committee, direct staff and vendors have role-scoped views. Vendor ticket/work-order access is constrained to the assigned vendor identity.
- Ticket changes, assignments, work-order lifecycle, incident changes, SLA policy updates and user notification-preference changes write audit evidence.

### SLA, escalation and notifications
- Society SLA policies support time zone, business days/hours, holidays, priority-specific response/resolution targets and escalation grace periods.
- A dedicated Compose SLA worker evaluates societies independently, writes idempotent escalation events/notifications, catches per-society failures, handles graceful shutdown and emits an atomic health heartbeat.
- The worker health check reports stale/degraded cycles. Compose health state alone does not deliver external alerts or restart an unhealthy-but-running process; production monitoring/orchestration must be configured.
- Users can configure ticket, work-order and SLA in-app notification categories. Preferences are user/society scoped and applied at notification insert time. Notification list/read state is recipient-only.
- The manual SLA evaluator endpoint remains available for authorized managers.

### Evidence and voice intake
- Ticket evidence and voice recordings use the shared storage adapter. Local persistent-volume and S3-compatible backends are supported; S3 uploads request server-side encryption and private cache semantics.
- JPEG, PNG, WebP, PDF, UTF-8 text and supported audio signatures are checked server-side. File sizes are capped at 10 MB (ticket evidence) and 25 MB (voice).
- ClamAV INSTREAM scanning is available. Production defaults to fail-closed when scanner configuration is missing/unavailable; a detected threat is rejected. The production scanner service itself must be provisioned.
- Downloads are authorization-checked, use private/no-store and nosniff headers, and safely encode filenames.
- Voice uploads store manual transcripts and can optionally call the OpenAI file-transcription endpoint using `gpt-transcribe`. A resident must explicitly opt in for each recording; the consent timestamp is stored. Transcripts remain editable and must be reviewed before ticket conversion. Without consent, provider credentials or a successful provider response, manual review remains available.
- Voice-to-ticket conversion uses an idempotency key, so retry after an interruption reuses the original ticket instead of creating a duplicate.

### Duplicate detection, incidents and reliability
- PostgreSQL trigram-based similar-ticket suggestions are available to managers. Managers must review and group tickets; automatic merges are intentionally disabled.
- Incident creation validates selected tickets and links them with an auditable lifecycle.
- Ticket create uses database-backed `Idempotency-Key` handling: a retry with the same payload replays the original response; reuse with a different payload is rejected. Idempotency records are private to their creator.
- Automated tests now cover ticket evidence cross-flat isolation, vendor-to-vendor boundaries, notification recipient/read ownership, resident common-area ticket insertion, idempotent ticket and voice conversion retries, voice transcription consent, malware-scanner fail-closed behaviour, object-storage safety, incident lifecycle and SLA worker health/failure isolation.

### PWA and offline complaint submission
- The service worker caches the public shell and static assets only. API traffic, uploads, downloads and private society data are not service-worker cached.
- An offline-only workspace can restore from tab-scoped session context after a reload; cached client context never authorizes server data access.
- Complaint drafts are saved to IndexedDB for up to seven days and replayed with the same idempotency key when connectivity returns. Browser draft storage is not encrypted at rest and should not be used on shared/untrusted devices.
- Offline use is limited to complaint drafts; ticket data, other server workflows, evidence uploads/downloads and background actions require connectivity.
- Offline complaint replay is gated on a fresh successful `/auth/me` session check after reconnect; it does not send queued mutations just because the browser reports network connectivity.
- Residents can discard locally queued drafts when a server-side validation or business rule rejects them.
- The API container no longer receives the database-owner seed credential. `SEED_DATABASE_URL` defaults to unset; the demo seed requires an explicit one-shot owner connection, and production runtime settings reject a configured seed-owner URL.


## Phase 2 remaining work — do not mark complete
- Confirm latest combined CI passes for the current branch head, including migrations 001–016, migration/seed repeatability, RLS smoke tests, frontend typecheck/lint/build and all API tests.
- Provision and validate production infrastructure: private S3 bucket/credentials, ClamAV daemon, OpenAI API key (only if automatic transcription is enabled), monitoring/alert delivery and orchestration-level unhealthy-worker remediation.
- Run real audio acceptance tests with representative Indian English, Hindi and code-switching, noisy recordings, long/short clips, and verify transcript quality and fallback behaviour. Current CI mocks the transcription provider; it does not call a live account.
- Define and implement an approved retention/deletion policy and test backup/restore for local and S3 evidence storage. No retention period is assumed by the code.
- Complete full cross-role end-to-end browser testing, accessibility checks, load/performance checks and production security review.
- The offline queue is functional for drafts but does not encrypt IndexedDB contents at rest; no offline read access, uploads, or cross-device sync are provided.
- Attach the ten original UI mockup PNGs when available and compare Phase 2 screens against the handoff references. The supplied guide did not include those PNGs, so pixel parity is not verified.
- No production deployment or production-provider validation has been performed.

## Verification policy
Only mark a feature implemented when its happy path, error path, authorization and audit behaviour are present and tested. Never treat a UI-only control or a stored SLA timestamp as a completed escalation workflow. No deployment has been performed.

## Phase 2 navigation, SLA settings and worker role (2 January 2027)
- Every signed-in page now sits in one shell with a role-filtered menu and sign-out. Managers, committee and the treasurer land on `/manager`, residents on `/home`, vendors and staff on `/my-work`. Pages outside a role's menu redirect to its home; API and RLS checks are unchanged and remain the authority.
- The SLA policy API accepts `HH:MM` and `HH:MM:SS`, so loaded settings save unchanged. The default policy now returns Monday to Saturday in the Monday=0 numbering used everywhere else.
- The SLA worker lists societies through the read-only `beamline_auth` role instead of the database owner.
- Checks run: migrations applied twice, seed twice, RLS smoke, `pytest` (35 passed), `npm run typecheck`, `npm run build`, and a Playwright pass of every menu page for all seven demo roles at 1440x900 and 390x844.
- Known gaps: SLA policy changes are not audited yet; `npm run lint` fails and is not part of CI; voice transcription is manual.
