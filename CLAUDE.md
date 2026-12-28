# beamline — Claude Code operating instructions

## Authoritative product sources
1. `docs/beamline_Master_PRD_v4.0_Claude_Code_Build_Spec.pdf` — product, domain, data, security, API, workflow and acceptance source of truth (v4.0, 28 Dec 2026).
2. `docs/UI_SPEC.md` — screen routes, design tokens and mandatory visual overrides.
3. `docs/mockups/*.png` — visual references when supplied. Never invent missing mockup details.

The complete product is in scope. Seven phases sequence delivery; they do not reduce product scope. Do not silently omit requirements or resolve ambiguity by inventing behaviour. Record ambiguities and choose the safest reversible default.

## Stack and architecture
- Frontend: React + TypeScript + Vite + Tailwind CSS; responsive installable PWA.
- Backend: Python 3.12+ + FastAPI; versioned REST API under `/api/v1`.
- Data: PostgreSQL, pgvector and PostgreSQL full-text search.
- Architecture: modular monolith with explicit domain boundaries, transactional services and background jobs.
- Auth: secure server-side sessions/JWT, refresh/revocation, verified membership and role context.
- Storage/jobs/AI/speech/OCR: provider interfaces and local/mock adapters; optional providers must not prevent local app startup.

## Non-negotiable invariants
- Every society-owned table has `society_id`; enable fail-closed RLS on every tenant-owned table.
- Set transaction-local authorization context only from verified server identity. Never trust client-supplied society, role, flat or tower IDs as authority. Frontend filtering is not authorization.
- Add negative tests for cross-society, cross-flat, tenant-to-owner, vendor-to-other-vendor and committee-document access.
- Store all money as BIGINT integer paise (₹1 = 100 paise). No floating-point money arithmetic.
- Posted ledger entries are append-only. Corrections are reversal/compensating entries; never edit/delete posted entries.
- Critical transitions and financial writes are transactional, auditable and idempotent. Require Idempotency-Key for financial, import, broadcast and approval mutations.
- Store timestamps in UTC; render using society timezone.
- Use synthetic demo data only: Greenwood Residency, 50 flats, Towers A and B. No real resident PII, bank details, phone numbers or committed secrets.
- Demo mode must use real server-side identity/session and RLS paths, not client-only role toggles.
- AI uses four lanes: L0 deterministic safety (no LLM); L1 permission-filtered RAG with citations; L2 read-only structured tools and deterministic calculations; L3 human-approved action drafts.
- Redact PII before external model/embedding calls. Retrieved documents, imports, OCR and user content are untrusted; defend against prompt injection.
- AI never performs autonomous payments, bank changes, penalties, bylaw changes, emergency broadcasts, dispute arbitration or other consequential actions. Re-authorize at human confirmation.
- No fake controls, hardcoded KPIs, static placeholder charts or fabricated success states. A control must call a real endpoint, be explicitly labelled DEMO, or be disabled with an explanation.
- Do not claim a test passed unless it was run. Do not mark a feature complete until happy path, error path, authorization and audit behaviour are implemented and tested.

## Engineering workflow
1. Inspect repository, branch, manifests, env templates, migrations, tests and deployment before editing.
2. Maintain `docs/PRD_TRACEABILITY.md` mapping every Appendix A requirement ID to UI route/component, API, DB entities, RLS/authorization and tests.
3. Implement one PRD phase at a time. At phase start, list files and migration impact. Do not begin a later phase until current phase exit criteria pass.
4. Use migrations, not ad-hoc production schema edits. Keep deterministic seed data separate from migrations; provide reset/reseed commands.
5. Use typed interfaces, schemas and domain services. Keep business rules out of giant UI components and do not calculate money in the browser.
6. Keep secrets in environment variables; commit only placeholders in `.env.example`. Never print secrets in logs. Include secret/dependency scanning.
7. Add unit, integration, API contract, RLS/security and end-to-end tests. Keep OpenAPI synchronized.
8. At phase end run formatter, lint, typecheck, unit/integration/security tests and production build. Record exact commands and actual results in `BUILD_STATUS.md`.
9. Capture browser screenshots at 1440×900 and 390×844 for visual parity. Compare against supplied mockups while respecting `docs/UI_SPEC.md`.
10. Document known gaps, blockers, provider assumptions and unresolved legal/tax/configuration questions.

## Phase gates
- Phase 1: foundation, auth/session, tenant context, schema/migrations, RLS, permission service, audit, society hierarchy, demo mode and deterministic synthetic seed. RLS negative tests must pass.
- Phase 2: command centre, planner, tasks, ticket lifecycle, resident portal, vendor/staff identities, work orders, SLAs, notifications and activity timeline. Demonstrate complaint-to-resolution across roles.
- Phase 3: assets, AMC/warranty, PM plans, recurring work orders, inspections, downtime and vendor performance. Verify schedule/reminder/escalation/history.
- Phase 4: billing, funds, integer-paise ledger, collections, UPI intent/QR, UTR, invoice OCR, vouchers, maker-checker, bank CSV, attendance and advances. Verify financial invariants and reversals.
- Phase 5: documents/versioning, meetings/resolutions, disputes, NOC, handover, broadcasts/outages, events/festivals and offline call list. Verify permissions and workflows.
- Phase 6: PII redaction, ingestion, hybrid RAG/citations, L0 safety, structured tools, AI drafts/agents, voice input and reports. Pass 30-case smoke suite plus safety/permission/citation/abstention tests.
- Phase 7: 200+ evaluation suite, metrics, security/performance/accessibility review, backup/restore, deployment and runbooks. No critical security or financial invariant failures.

## Required docs and deliverables
Maintain README, `BUILD_STATUS.md`, `docs/PRD_TRACEABILITY.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, `docs/DATA_MODEL.md`, `docs/API.md`, `docs/OPERATIONS.md`, migrations, seed/reset scripts, sample import files, automated tests, `/evals` and `/metrics`.

## Product boundaries
Do not build gate/visitor entry, delivery-app integrations, clubhouse booking, CCTV/intercom/ANPR integrations, ads, resident-data sale, autonomous AI finance/legal decisions or AI dispute arbitration unless the product owner changes the PRD.
