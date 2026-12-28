# Synthetic seed data

Run from `apps/api` after applying migrations:

```bash
python -m app.demo_seed
```

Seed is deterministic/idempotent and creates Greenwood Residency, Towers A/B, 5 floors per tower, 5 flats per floor (50 total), and six synthetic role identities.

Demo password for every seeded identity: `GreenwoodDemo!2026` (local demo only; override `DEMO_PASSWORD` before exposing a demo deployment). Seed data contains no real resident information.

The initial Phase 1 seed establishes the identity and hierarchy baseline. Asset/vendor/RAG and sample import fixtures are added in their respective phases.
