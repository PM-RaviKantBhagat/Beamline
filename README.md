# beamline

**Building operations, intelligently managed.**

beamline is the complete AI-powered operating system for Indian residential housing societies. The product unifies operations, maintenance, finance, vendors, workforce, governance, resident experience, communications and permission-aware AI.

## Product source of truth
- Master PRD v4.0 (28 Dec 2026): complete product scope, workflows, data model, security, API, AI boundaries, roadmap and acceptance criteria.
- UI/UX Handoff Guide (28 Dec 2026): brand, design tokens, route mapping, screen overrides and phased implementation instructions.
- See `CLAUDE.md`, `docs/UI_SPEC.md`, `docs/PRD_TRACEABILITY.md` and `BUILD_STATUS.md`.

## Planned architecture
- Web/PWA: React, TypeScript, Vite, Tailwind CSS.
- API: FastAPI, Python 3.12+.
- Database: PostgreSQL + pgvector + PostgreSQL FTS.
- Architecture: modular monolith with background jobs and provider abstractions.

## Demo safety
The initial demo tenant is **Greenwood Residency** with synthetic data only (50 flats across Towers A and B). Never put real resident PII, bank details, phone numbers or secrets into seed data or the repository. Demo mode must use server-side authentication and RLS.

## Current state
This repository was empty at initial inspection. Planning documents are being established before application code, following PRD §10.1 and the UI handoff Prompt A. See `BUILD_STATUS.md` for phase status and the Phase 1 approval gate.

## Planned local setup
Setup commands and environment variables will be documented when the Phase 1 scaffold is implemented. No runtime commands are claimed yet.
