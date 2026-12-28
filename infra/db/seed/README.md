# Greenwood Residency synthetic seed

Run from repository root after applying migrations:

```bash
cd apps/api
python -m app.demo_seed
```

The seed is deterministic and idempotent. It creates:
- Greenwood Residency in Asia/Kolkata.
- Towers A and B; five floors per tower; five flats per floor (50 total).
- Six synthetic identities: manager, secretary, treasurer, owner, tenant and vendor.
- Three synthetic vendors, six assets, three knowledge documents and full-text-search chunks.
- No real resident PII, phone numbers, bank accounts or personal addresses.

All seeded accounts use the local demo password `GreenwoodDemo!2026`. Change it before any shared demo environment; never use these credentials in production.

## Fixtures
- `fixtures/whatsapp_export.csv`: synthetic sample messages for the future human-reviewed WhatsApp import workflow.
- `fixtures/bank_statement.csv`: synthetic statement rows with integer-paise amounts for future bank reconciliation.

These CSVs are fixtures only. Import/reconciliation workflows are not represented as complete in Phase 1.
