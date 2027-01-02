# beamline API conventions

Base path: `/api/v1`. OpenAPI is served at `/api/v1/openapi.json`.

## Current endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/ready` | Database readiness |
| POST | `/api/v1/auth/login` | Authenticate with email, password and selected role |
| POST | `/api/v1/auth/logout` | Revoke the current session server-side and clear the cookie |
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

## Phase 2 — Core operations

All endpoints below require the secure `beamline_session` cookie and a verified active membership. Tenant context is applied before each query; PostgreSQL RLS remains authoritative.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/operations/command-center` | Authorized ticket counts, priority queue and planner tasks |
| GET | `/api/v1/tickets` | Role-scoped ticket list; optional `status_filter` |
| GET | `/api/v1/operations/assignees` | Active in-society staff and user-linked vendors (manager roles) |
| GET | `/api/v1/operations/sla-policy` | Read society SLA calendar and priority targets |
| PUT | `/api/v1/operations/sla-policy` | Configure business days, hours, holidays, targets and grace period (manager roles) |
| POST | `/api/v1/operations/sla/evaluate` | Create idempotent overdue escalations and notify managers (manager roles) |
| POST | `/api/v1/tickets` | Create a complaint with priority, category and location |
| GET | `/api/v1/tickets/{ticket_id}` | Ticket detail and visible event timeline |
| POST | `/api/v1/tickets/{ticket_id}/transition` | Apply a permitted lifecycle transition |
| POST | `/api/v1/tickets/{ticket_id}/assign` | Create an assignment and linked work order; notify the assignee (manager roles) |
| POST | `/api/v1/work-orders/{work_order_id}/verify` | Verify completed work and close a pending ticket (manager roles) |
| GET | `/api/v1/work-orders` | Assigned work orders visible to the current role |
| POST | `/api/v1/work-orders/{work_order_id}/respond` | Acknowledge, decline, start, block or complete assigned work |
| GET | `/api/v1/tasks` | Planner tasks visible to the current role |
| POST | `/api/v1/tasks` | Create a planner task (manager roles) |
| PATCH | `/api/v1/tasks/{task_id}` | Update an authorized task state |
| GET | `/api/v1/activity` | Role-scoped activity timeline |
| GET | `/api/v1/notifications` | Current user's notifications |\n| POST | `/api/v1/voice-intakes` | Upload an audio complaint (25 MB maximum) |\n| GET | `/api/v1/voice-intakes` | List voice intakes visible to the current user |\n| GET | `/api/v1/tickets/{ticket_id}/similar` | Find potential repeat issues by category and title similarity (manager roles) |\n| GET | `/api/v1/incidents` | List grouped incidents (manager roles) |\n| POST | `/api/v1/incidents` | Group two or more tickets into an incident (manager roles) |\n| PATCH | `/api/v1/incidents/{incident_id}` | Update incident status and summary (manager roles) |\n| PUT | `/api/v1/voice-intakes/{intake_id}/transcript` | Save/review the complaint transcript |\n| POST | `/api/v1/voice-intakes/{intake_id}/ticket` | Convert a reviewed voice intake into a ticket |
| POST | `/api/v1/notifications/{notification_id}/read` | Mark an owned notification read |
| POST | `/api/v1/notifications/{notification_id}/read` | Mark an owned notification read |

Work-order responses follow an explicit state machine: offered → acknowledged/declined → in progress/blocked → completed → verified. Invalid transitions return 409. Assignments notify the linked staff/vendor account; vendors without an in-app user account are not assignable through this portal. Ticket creation calculates response and resolution deadlines using the society's configured timezone, business days, working hours and holiday list. The overdue evaluator applies the configured grace period and pauses resolution escalation while waiting for parts, resident input or approval. Escalation rows are unique per ticket and escalation type; managers can run evaluation through the API. The SLA worker invokes the evaluator automatically. Voice intake stores recordings and supports manual transcript review; speech recognition provider integration remains outstanding. Ticket transitions are validated by the API state machine and recorded in `ticket_events`. Response and resolution deadlines are stored separately. P0 uses a deterministic short response deadline; production SLA calendars, holidays and escalation scheduling remain to be completed before Phase 2 exit.
