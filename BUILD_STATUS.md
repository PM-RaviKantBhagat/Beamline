# beamline build status

Last updated: 2026-12-28

## Repository inspection
- Repository: `PM-RaviKantBhagat/Beamline`
- Default branch: `main`
- Initial repository size reported by GitHub: 0 KB (empty repository).
- No existing manifests, application source, migrations, tests, environment templates or deployment configuration were present at inspection.
- Product sources reviewed: Master PRD v4.0 (20 pages) and UI/UX Handoff Guide (4 pages).
- The handoff references ten individual mockup PNGs, but those PNG files were not included in the supplied uploads.

## Phase tracker
| Phase | Scope | Status | Exit evidence |
|---|---|---|---|
| 1 | Platform foundation | Planning artifacts prepared; implementation not started | Pending product-owner approval of Phase 1 plan; then migrations, seed and RLS tests |
| 2 | Core operations | Not started | Complaint-to-resolution E2E across resident, manager and assignee |
| 3 | Assets & maintenance | Not started | PM scheduling, reminders, escalation and auditable history |
| 4 | Finance & workforce | Not started | Paise/ledger/idempotency/reversal/approval/reconciliation tests |
| 5 | Governance & community | Not started | Permission tests and complete governance/community workflows |
| 6 | AI & knowledge | Not started | 30-case smoke suite plus permission/citation/abstention/action-safety tests |
| 7 | Evaluation & release | Not started | 200+ evals, security/performance/accessibility, backup/restore, deployment/runbooks |

## Current deliverables
- [x] Repository inspection
- [x] Root `CLAUDE.md` build guardrails
- [x] `docs/UI_SPEC.md` route and visual specification
- [x] `docs/PRD_TRACEABILITY.md` Appendix A ID inventory and implementation mapping baseline
- [x] `BUILD_STATUS.md` phase tracker
- [ ] Store original PRD PDF and UI/UX handoff PDF under `docs/`
- [ ] Add the ten individual PNG mockups under `docs/mockups/`
- [ ] Phase 1 file/migration plan approved
- [ ] Phase 1 application implementation and tests

## Phase 1 proposed deliverables (approval required before code)
1. Monorepo scaffold: `apps/web`, `apps/api`, `packages/contracts`, `infra/db/migrations`, `infra/db/seed`, `tests`, `docs`.
2. Frontend shell: design tokens, BeamlineLogo, light sidebar, top bar, role-aware navigation and visible DEMO MODE state.
3. FastAPI foundation: health/readiness, auth/session, verified tenant context, membership/permission service, structured errors and OpenAPI.
4. PostgreSQL migrations: extensions, identity/membership/roles, society/tower/floor/flat hierarchy, audit log, foundational tenant tables, RLS helper functions/policies, financial integer-paise ledger foundation and constraints.
5. Greenwood Residency seed: synthetic society, 2 towers, 50 flats, sample roles/memberships, assets, vendors, knowledge docs and sample import fixtures; deterministic, idempotent and resettable.
6. Security tests: cross-society, cross-flat, tenant-to-owner, vendor-to-vendor and committee-document denial, plus missing/invalid tenant context.
7. CI/local developer commands, `.env.example`, README setup and test instructions.

No application code or database migration has been written yet. Do not report unrun tests as passing.
