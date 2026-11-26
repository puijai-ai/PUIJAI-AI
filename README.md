# PUIJAI — Thai Conversational Mental-Health Risk Detection Platform

**Status:** `APPROVED Phase 0 Baseline v1.2 (2026-11-26) — Phase 1 Conditional In Progress`  
**Touchpoints:** LINE Official Account (LINE OA) & Mobile Responsive Web (LIFF + Mobile Browser)

## Core Specifications & Contracts

- **Project Blueprint & 8-Model Governance:** [docs/PROJECT_BLUEPRINT.md](docs/PROJECT_BLUEPRINT.md)
- **System Architecture & Technical Specification:** [docs/ARCHITECTURE_SPEC.md](docs/ARCHITECTURE_SPEC.md)
- **Public / LIFF / Mobile Web OpenAPI 3.1 Contract:** [docs/openapi.yaml](docs/openapi.yaml)
- **Internal Backend ↔ AI Engine JSON Schema:** [docs/internal_ai_contract.schema.json](docs/internal_ai_contract.schema.json)
- **Product, Thai Mobile UX & PDPA Brief:** [.unslop/brief.md](.unslop/brief.md)

## Repository Layout

| Directory | Purpose | Status |
| :--- | :--- | :--- |
| `docs/` | Blueprint, Architecture Spec, OpenAPI `3.1`, Internal AI Schema | Draft v1.2 (Pending Round-3 Review) |
| `database/` | Supabase CLI workspace (`--workdir database`): Migrations `0001`–`0004`, `pgTAP` RLS + Storage tests | Draft v1.2 (Awaiting live Postgres run) |
| `backend/` | FastAPI LINE Webhook Gateway, Auth Exchange, REST API, `pgmq` worker | Locked until Phase 2 approval |
| `ai-engine/` | 7-Stage Thai Mental-Health Risk Engine & Hybrid RAG | Locked until Phase 2 approval |
| `frontend/` | Next.js LIFF & Mobile Responsive Web (`320px–1280px`) | Locked until Phase 2 approval |
| `tests/` | Static Foundation Validator (`Gate G-01`) & future E2E/Security suites | Gate `G-01` validator active |

## Verification Commands

### Static Contract & SQL Audit (`Gate G-01` — Static Only, NOT Runtime Proof)
```powershell
python tests/validate_foundation.py
```

### Live Supabase Database & `pgTAP` RLS Verification (`Gate G-04` — Requires Supabase CLI + Docker/Live Project)
```powershell
supabase --workdir database db reset
supabase --workdir database test db
supabase --workdir database db advisors
```
