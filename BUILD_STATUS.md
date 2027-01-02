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
- Added migration `003_phase2_core_operations.sql`: tickets, immutable ticket events, planner tasks, work orders, notifications and activity events.
- Added fail-closed RLS and role/resource-scoped policies for residents, managers, assignees, vendors and staff.
- Added FastAPI endpoints for command-centre data, tickets, ticket transitions, assignment/work-order creation, assignee work-order responses, planner tasks, activity and notifications.
- Ticket lifecycle validates allowed transitions, separates response and resolution deadlines, records events and supports resident-visible updates and authorized reopening.
- Added 12 synthetic sample tickets and four planner tasks to the idempotent demo seed.
- Added a live command-centre UI with API-backed priority queue, task planner and task completion.
- Added a ticket workspace with search/filter, complaint creation, lifecycle actions, SLA dates and event timeline.
- Added Phase 2 route/API documentation and route/lifecycle tests.
- Added manager-side assignment directory, staff/vendor assignment panel, assignee work portal, work-order verification and manager closure.
- Added assignee notifications, explicit work-order transition validation and work-order visibility in ticket detail.
- Added resident home with request summaries and visible ticket updates, plus personal notification centre and mark-read action.
- Added configurable society SLA policies (timezone, business days/hours, holidays, per-priority response/resolution targets and escalation grace period), business-calendar deadline calculation at ticket creation, and idempotent overdue escalation evaluation with manager notifications.
- Added SLA settings UI and manual evaluator action. Added a dedicated Compose SLA worker that periodically evaluates active societies and creates idempotent escalations and manager notifications using RLS-scoped runtime sessions.
- CORS permits the planner's PATCH task-status action.

## Phase 2 remaining work — do not mark complete
- Validate worker operations under production service supervision, including alerting, graceful shutdown and multi-tenant failure recovery.
- Ticket attachment upload/list/download and tenant-scoped metadata are implemented with local persistent-volume storage. Server-side file-signature validation now rejects MIME-spoofed JPEG, PNG, WebP, PDF and UTF-8 text uploads; production shared object storage, malware scanning and retention remain.
- Evidence and voice-recording downloads now send `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`; integration tests assert these headers for resident and manager access. This prevents shared-cache retention and MIME sniffing of private uploads.
- Voice audio intake, transcript review and conversion into a ticket are implemented. Audio container/frame signatures are validated server-side, authorized users can replay/download the original recording, and a database-backed conversion claim prevents concurrent duplicate ticket creation (migration 011). Automatic speech recognition provider integration remains.
- Added PostgreSQL trigram-based similar-ticket suggestions, manager-reviewed incident grouping, ticket-to-incident links and incident status updates. Automatic merges are intentionally disabled; a manager must review and group tickets.
- Added unit tests for accepted/rejected attachment and audio signatures, plus API integration tests for voice upload, recording access, transcript review, ticket conversion, duplicate conversion rejection and MIME spoofing. CI now applies migrations 008–011 and re-applies them during repeatability verification.
- Added manager-only incident detail retrieval and ticket-linked internal audit events for incident status changes; integration coverage exercises grouping, duplicate rejection, detail visibility and lifecycle events.
- Complete resident PWA/offline behaviour, resident notification preferences and full own-flat/common-area ticket intake.
- Add end-to-end API/RLS tests for resident privacy, cross-flat isolation, vendor assignment boundaries, state transitions, incident visibility and notification ownership.
- Confirm the expanded CI workflow passes on the latest branch head, including migrations 008–010, repeatability, RLS smoke tests and upload-validation tests.
- Attach the ten original UI mockup PNGs when available and compare the Phase 2 screens against the references.

## Verification policy
Only mark a feature implemented when its happy path, error path, authorization and audit behaviour are present and tested. Never treat a UI-only control or a stored SLA timestamp as a completed escalation workflow. No deployment has been performed.

## Phase 2 navigation, SLA settings and worker role (2 January 2027)
- Every signed-in page now sits in one shell with a role-filtered menu and sign-out. Managers, committee and the treasurer land on `/manager`, residents on `/home`, vendors and staff on `/my-work`. Pages outside a role's menu redirect to its home; API and RLS checks are unchanged and remain the authority.
- The SLA policy API accepts `HH:MM` and `HH:MM:SS`, so loaded settings save unchanged. The default policy now returns Monday to Saturday in the Monday=0 numbering used everywhere else.
- The SLA worker lists societies through the read-only `beamline_auth` role instead of the database owner.
- Checks run: migrations applied twice, seed twice, RLS smoke, `pytest` (35 passed), `npm run typecheck`, `npm run build`, and a Playwright pass of every menu page for all seven demo roles at 1440x900 and 390x844.
- Known gaps: SLA policy changes are not audited yet; `npm run lint` fails and is not part of CI; voice transcription is manual.
