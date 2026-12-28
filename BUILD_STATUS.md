# beamline build status

Last updated: 2026-12-28

## Repository and source inspection
- Repository: `PM-RaviKantBhagat/Beamline`; implementation branch: `phase-1/platform-foundation`; base: `main`.
- Reviewed Master PRD v4.0 and UI/UX Handoff Guide dated 28 Dec 2026.
- The UI handoff references ten individual mockup PNGs; those image files were not included in the supplied uploads.
- Product scope remains all seven phases. This branch is implementing Phase 1 only.

## Phase tracker
| Phase | Scope | Status | Exit evidence |
|---|---|---|---|
| 1 | Platform foundation | In progress — scaffold, auth, initial migration, seed and shell committed; validation pending | Must run clean setup, migration/reseed, auth, RLS negative tests, typecheck, lint, tests and production build |
| 2 | Core operations | Not started | Complaint-to-resolution E2E across resident, manager and assignee |
| 3 | Assets & maintenance | Not started | PM scheduling, reminders, escalation and auditable history |
| 4 | Finance & workforce | Not started | Paise/ledger/idempotency/reversal/approval/reconciliation tests |
| 5 | Governance & community | Not started | Permission tests and complete governance/community workflows |
| 6 | AI & knowledge | Not started | 30-case smoke suite plus permission/citation/abstention/action-safety tests |
| 7 | Evaluation & release | Not started | 200+ evals, security/performance/accessibility, backup/restore, deployment/runbooks |

## Phase 1 implementation committed
- [x] React + TypeScript + Vite frontend shell with responsive navigation and design tokens.
- [x] Role-selectable synthetic demo login UI.
- [x] FastAPI health/readiness, login, identity revalidation, tenant context and society overview endpoints.
- [x] JWT signing/verification and password hashing utilities.
- [x] PostgreSQL migrations: identity, society hierarchy, audit, idempotency, integer-paise ledger, assets, vendors and permission-scoped knowledge documents.
- [x] Initial RLS policies and immutable-ledger trigger.
- [x] Synthetic seed generator for Greenwood Residency (2 towers, 50 flats, seven identities, three vendors, six assets, three knowledge documents and FTS chunks).
- [x] Docker Compose, API Dockerfile, local DB roles bootstrap and CI workflow.
- [x] Authentication/token unit tests and PostgreSQL RLS smoke test (cross-society, cross-flat, tenant-to-owner, vendor-to-vendor and committee-document visibility).
- [x] Explicit role is now passed from the login selector to the API.
- [x] Authentication lookup uses a separate backend-only database connection; runtime app connection remains subject to RLS.
- [x] Extension order corrected so citext is installed before the users table.

## Known validation gaps — do not mark Phase 1 complete
- [x] Frontend dependency install, TypeScript check and production build passed in CI run 52286708997.
- [x] CI run 52286917585: Python suite passed (7 tests) after the login query cast fix.
- [x] CI run 52286708997: both migrations, synthetic seed and RLS smoke checks passed.
- [x] CI run 52286708997: frontend typecheck and production build passed.
- [ ] CI pytest initially failed on an untyped optional role parameter in the login query; fixed with an explicit text cast in commit bb2e674. Re-run pending.
- [x] CI run 52286917585: runtime role grants and RLS negative cases passed.
- [ ] Verify login and membership revocation end-to-end using the dedicated auth lookup connection.
- [ ] Add original PRD/UI handoff PDFs and ten named mockup PNGs to repository docs when supplied.
- [ ] Expand RLS coverage and API authorization tests for missing/invalid context, cross-society, cross-flat, tenant-to-owner, vendor-to-vendor and committee-document denial.
- [ ] Review local bootstrap credentials before any shared deployment. They are local-only and must be replaced.

## Local run sequence
1. `docker compose up -d db`
2. Apply `infra/db/migrations/001_platform_foundation.sql` and `002_phase1_reference_domains.sql` as `beamline_owner`.
3. Install API dependencies in Python 3.12 environment from `apps/api/requirements.txt`.
4. Set `DATABASE_URL` to the RLS-enforced `beamline_app` role and `AUTH_DATABASE_URL` to backend-only `beamline_auth`.
5. Run `python -m app.demo_seed` from `apps/api`.
6. Run API with `uvicorn app.main:app --reload`.
7. Run frontend with `npm install && npm run dev`.

No tests or production build are claimed as passing until their actual CI output is inspected.
