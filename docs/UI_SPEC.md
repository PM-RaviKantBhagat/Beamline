# beamline UI specification

Aligned to Master PRD v4.0 and the UI/UX Handoff Guide dated 28 Dec 2026.

## Global visual system
- Canvas: `#F9FAFB`; surfaces/cards/sidebar: `#FFFFFF`; border: `#E5E7EB`; primary ink: `#111827`.
- Brand indigo: `#4F46E5`; red: `#DC2626`; amber: `#D97706`; emerald: `#059669`; slate: `#475569`.
- Typography: Inter or Plus Jakarta Sans. Lowercase bold `beamline` wordmark. Mark: rounded-square with three bars; middle bar indigo.
- Desktop sidebar is always light white, including screens whose reference mockups show a dark sidebar. Cards have 1px hairline borders and minimal/no shadow.
- No house clip-art, ads, AI sparkle icons or decorative glow. Use tabular numerals for INR, flat IDs, ticket IDs, dates, counts and percentages.
- No literal KPI values or static placeholder charts. All operational figures and charts come from authorized API/database results.

## Responsive behaviour
- Under 768px: stacked, mobile-first layout, 360px-friendly, mobile bottom navigation and large touch targets.
- 768–1279px: split-pane layout.
- 1280px and above: full three-column workbench where appropriate.
- Hide unauthorized sections (including Approvals, Private Disputes and Committee Documents) rather than exposing disabled links to roles without access.

## Route and screen map
| Reference | Route(s) | Roles | Required layout and behaviour |
|---|---|---|---|
| 01 sitemap architecture | Navigation shell | All | Five role swimlanes converge into shared L0–L3 AI and RLS layer. Label PRD v4.0; clean placeholder wireframe text. |
| 02 command center | `/manager` | Manager | Morning briefing KPI strip, pinned P0 outage, priority action queue, time-block planner, right AI panel and EOD summary toggle. Remove AI sparkle and “Rain forecast: low”. |
| 03 ticket detail | `/tickets`, `/tickets/:id` | Manager, owner, tenant, security head | Split list/detail, separate response/resolution SLA badges, repeat issue badge (e.g. B-304), lifecycle stepper, Resident-Visible Updates vs Internal Notes. Light sidebar. Correct labels: Uploaded, Shaft Diagram, Primary Plumber. |
| 04 mobile PWA trio | `/resident`, `/tickets/new`, `/vendor` | Owner, tenant, vendor, staff | 360px cards, tower-scoped outage, dues, raise ticket, English/Hinglish voice note, UPI intent/QR and UTR, vendor accept/ETA/decline. Guard Shift only for direct staff/security head, not variable plumber. |
| 05 assets & PM | `/assets` | Manager, treasurer, president | Asset/AMC register, overdue PM and expiring AMC chips, detail drawer, downtime chart, inspection checklist, Generate PM Work Order. Show “AI surfaces patterns; cannot certify safety”. |
| 06 payouts & OCR | `/payouts` | Treasurer, secretary, president, manager | Bank-detail change freeze/dual approval, five fund bucket cards, payout batches with tier/variance/duplicate badges, editable Tesseract.js OCR invoice drawer, Approve Clean Lines and Hold & Question. Light sidebar. |
| 07 collections heatmap | `/collections` | Treasurer, manager | Fund tabs, side-by-side 5×5 Tower A/B flat heatmaps (Paid, UTR Pending, Partial, Overdue, Unpaid, Disputed), bank CSV auto-match drawer, Tally CSV export. DB-derived BIGINT paise totals; no highlight flare. |
| 08 WhatsApp review queue | `/onboarding`, `/governance` | Manager, secretary, president | Tabs for WhatsApp Import, Documents & Versions, Meetings, Resolutions, NOC, Handover, Private Disputes. Noise-stripped summary; three staging queues (Rules, Vendors, Open Tickets), conflict and sarcasm-risk chips. Light sidebar. |
| 09 broadcasts & outages | `/broadcasts` | Manager, secretary, president, security head | Targeted composer, mandatory dispatch confirmation with headcount, pinned active outage synced to RAG, printable offline senior call list, event cards. Safety note must remain untruncated. Label A-102, A-301, B-103, B-204 call list as society-wide. Light sidebar. |
| 10 AI evals & metrics | `/evals`, `/metrics` | All (demo showcase) | Four-lane traces (cited L1 RAG, RBAC refusal, L0 safety bypass), eval scorecards, horizontal bars and trace table. All numbers from actual eval runner outputs: 30-case smoke suite expandable to 200+. No hardcoded placeholders. |

## Additional print views
Implement A4 print CSS for: Technician Payout Voucher, Resident Service Job Slip, Digital Payment Receipt, and one-page Monthly Committee Executive Report.

## Interaction and state requirements
Every button, filter, tab, modal, and form must call a real backend endpoint or clearly identify a DEMO-only action; otherwise disable it with an explanation. Provide loading, empty, error, 403 and 422 states. Do not expose internal ticket notes to residents. Every displayed value must respect server authorization and role scope.

## Reference asset availability
The handoff guide names ten PNGs under `docs/mockups/`, but the current supplied handoff is a PDF only; those ten individual PNG files were not included in the uploaded materials. Do not fabricate or claim pixel parity against missing assets. Add them to `docs/mockups/` when supplied. The embedded pages in the handoff PDF provide route/override tables, not the ten full-screen mockup files.
