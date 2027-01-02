# beamline data model — Phase 1 baseline

## Identity and tenant hierarchy
- `users`: global login identity and password hash.
- `societies`: tenant boundary and timezone.
- `memberships`: user-to-society role and optional flat binding.
- `towers`, `floors`, `flats`: society hierarchy and resident flat scope.

## Platform integrity
- `audit_logs`: actor, action, target, metadata and timestamp.
- `revoked_sessions`: session ids cancelled by logout.
- `idempotency_keys`: tenant-scoped idempotent mutation registry.
- `ledger_entries`: immutable debit/credit entries with BIGINT paise amounts.

## Phase 1 reference domains
- `vendors`: vendor identity and optional linked user.
- `assets`: society equipment register.
- `knowledge_documents`: source, visibility, version and effective date.
- `document_chunks`: full-text search plus optional pgvector embedding.

## Invariants
- Tenant-owned records carry `society_id` and have RLS enabled and forced.
- Money is stored only as integer paise.
- Posted ledger entries cannot be updated or deleted.
- Document chunks inherit access through their parent document's visibility policy.
- Demo data is deterministic and synthetic.

See migration files for exact columns, constraints, indexes, RLS policies and triggers.
