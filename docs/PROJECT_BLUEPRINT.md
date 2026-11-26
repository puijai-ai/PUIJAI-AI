# PUIJAI AI Competition — Project Blueprint

**Document Status:** `APPROVED BASELINE v1.2 (2026-11-26 — PM & User Signed Off | Phase 1 Conditional In Progress)`  
**Linked Architecture Specification:** `docs/ARCHITECTURE_SPEC.md`  
**Linked API Contracts:** `docs/openapi.yaml` (Public/LIFF/Mobile Web) & `docs/internal_ai_contract.schema.json` (`backend` ↔ `ai-engine`)

---

## 1. Project Goal & Scope Control

### 1.1 Confirmed Mission `[VERIFIED: user specification]`
Deliver **PUIJAI**, a Thai-language conversational context **mental-health risk-signal detection platform** operating across **LINE Official Account (LINE OA)** and **Mobile Responsive Web (LIFF + Mobile Browser)**.  
The platform prioritizes **clinical safety, detection accuracy, and Thai PDPA privacy** with no rigid deadline pressure.

> **Clinical Positioning Boundary:** PUIJAI performs **conversational risk-signal screening, supportive guidance, and verified crisis escalation** (`สายด่วนสุขภาพจิต 1323`, `1669`). It is **not** a medical diagnostic instrument (`ไม่ใช่การวินิจฉัยโรคทางการแพทย์`).

### 1.2 In-Scope (Core Deliverables)
1. **LINE OA Conversational Touchpoint:** Raw-body `X-Line-Signature` HMAC-SHA256 verification, `< 300ms` webhook ACK, `webhookEventId` idempotency, `pgmq` async worker, typing loading indicator, free `replyToken` (`< 50s`) with `pushMessage` (`X-Line-Retry-Key`) fallback, and private media upload (`image`/`audio`) to Supabase Storage.
2. **Unified Identity & Mobile Responsive Web / LIFF (`frontend/`):** Same-Provider LINE OIDC `id_token` exchange into native Supabase Auth (`auth.users` + `auth.sessions`), PDPA explicit consent UI (`GET /api/v1/consents/active` + `POST /api/v1/consents`), wellness check-in forms (`POST /api/v1/wellness-checkins`), risk-trend summary view, cursor-paginated chat history, and PDPA data export (`POST` + `GET`) / account erasure (`POST /api/v1/me/account/erase`) adhering to the `320px–1280px` Thai mobile standard.
3. **Supabase Data & Security Layer (`database/`):** `public` & `private` schema isolation, Thai pre-tokenized FTS + `pg_trgm` + dimension-safe `pgvector` (`extensions.halfvec` — vector dimension & HNSW index deferred until verified Embedding Provider evidence is supplied), `pgmq` queues, `private.data_exports` with two-phase Storage cleanup (`storage_path` preserved until Worker deletion confirmation + failure retry/audit), composite `private.idempotency_keys (user_id, endpoint, key_uuid)`, and `((select auth.uid()) = user_id)` Row-Level Security on every table.
4. **Guarded 7-Stage Mental-Health Risk AI Engine (`ai-engine/`):** Thai NFC normalization + PII redaction before external LLM calls, deterministic `< 20ms` self-harm/crisis pre-gate (`1323`/`1669`) and prompt-injection filter, multi-turn context risk classifier (`none | low | moderate | high | critical`), Thai Hybrid RAG, strict schema-validated JSON output across `/internal/v1/ai/respond`, `/internal/v1/ai/assess-checkin`, and `/internal/v1/ai/ingest`, post-generation citation/claim validator, and rolling 8-turn memory summarization.
5. **Automated Evidence Suite (`tests/` & `database/tests/`):** Static contract gate (`G-01`), Webhook HMAC/replay tests (`G-02`), AI safety/crisis/PDPA guardrail tests (`G-03`), live PostgreSQL `pgTAP` RLS + Storage (`user-media` & `user-exports`) isolation tests (`G-04`), and Playwright `320px/375px` mobile ergonomics checks (`G-05`).

### 1.3 Out-of-Scope (Strict Non-Goals — Reject Unapproved Additions)
- Standalone native iOS/Android binaries outside LINE OA & Mobile Responsive Web / LIFF.
- Medical diagnosis claims, medication prescriptions, or regulated superlatives (`"100%"`, `"หายขาด"`, `"ดีที่สุด"`).
- Payment gateways, SaaS billing, or multi-tenant commercial admin suites unless approved via Change Control.
- Direct browser-to-LLM or browser-to-`service_role` calls.

---

## 2. 8-AI-Model Work Allocation & File Ownership Matrix `[VERIFIED: user roster]`

Each of the **8 AI Models** holds a distinct role with clear separation between **Specification, Research, Implementation, QA, Review, and Independent Audit**. Cross-boundary edits require PM (`AI-01`) + Architect (`AI-02`) sign-off. `AI-03`–`AI-08` remain strictly locked until Round-3 PM Review passes and the user explicitly authorizes Phase 1/2 dispatch.

| Slot | Assigned Model `[VERIFIED]` | Confirmed Role | Primary Scope & Ownership | Upstream Inputs | Required Evidence Artifact |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **AI-01** | **Gemini 4 Neon** | **Project Manager** | `docs/PROJECT_BLUEPRINT.md`, `README.md`, Gate Sign-Off & Scope Governance | User goals, Gate evidence from `AI-02`..`AI-08` | Round gate verdicts (`APPROVED` / `APPROVED WITH CONDITIONS` / `REJECTED`) with `Verified` vs `Unverified` proof |
| **AI-02** | **Gemini 4 Carbon** | **AI Architect** | `docs/ARCHITECTURE_SPEC.md`, `docs/openapi.yaml`, `docs/internal_ai_contract.schema.json`, `.unslop/brief.md`, DB/RLS schema design | PM Rework Orders & User Constraints | Reconciled OpenAPI 3.1, Internal AI JSON Schema, SQL DDL/RLS design & Architecture Spec |
| **AI-03** | **Gemini 4 Argon** | **Thai NLP Researcher** | Thai mental-health risk taxonomy, crisis/implicit-distress lexicons, Thai tokenization (`search_tokens`) benchmarks, curated psychoeducation RAG corpus & Thai Golden Evaluation Set (`docs/nlp/*`, `ai-engine/research/*`) | Approved `docs/ARCHITECTURE_SPEC.md` §6, `internal_ai_contract.schema.json` | Thai risk rubric, crisis recall benchmark design, tokenization evaluation report & curated source citations |
| **AI-04** | **Gemini 4 Hydrogen** | **Lead Developer** | Application & DB implementation (`database/migrations/*`, `database/seed.sql`, `backend/*`, `ai-engine/*`, `frontend/*`) strictly conforming to `AI-02` contracts and `AI-03` Thai NLP specs | Approved `openapi.yaml`, `internal_ai_contract.schema.json`, `database/migrations/*`, `AI-03` specs | Clean build, typecheck, OpenAPI/JSON schema conformance, and live migration run logs |
| **AI-05** | **Gemini 3.8 Flash** | **QA / Testing** | Automated test suites (`tests/contract/*`, `tests/ai/*`, `tests/security/*`, `tests/e2e/*`, `database/tests/*`) covering HMAC, idempotency, Thai guardrails, `pgTAP` RLS/Storage, and Playwright `320px/375px` | Outputs of `AI-03` (Golden Set) & `AI-04` (Services) | Live `pytest`, `pgTAP`, and Playwright execution reports (`exit 0`) with measured latency & recall |
| **AI-06** | **Claude Opus 5.5** | **Principal Reviewer** | Deep technical & safety review across `docs/*`, `database/*`, `backend/*`, `ai-engine/*` (concurrency, SQL/RLS edge cases, crisis safety logic, failure recovery) | PRs / deliverables from `AI-02`, `AI-03`, `AI-04` | Written Principal Review sign-off listing Blocker/Major findings verified resolved |
| **AI-07** | **Claude Sonnet 5.5** | **UX / Code Reviewer** | UX, Thai mobile craft (`320px–1280px`, `.unslop/brief.md` typography/contrast/touch targets) & code maintainability review across `frontend/*` and `backend/*` | `AI-04` implementation & `AI-05` Playwright screenshots | UX & Code Review checklist proving zero Thai clipping, `>= 4.5:1` contrast, and clean code standards |
| **AI-08** | **GPT-OSS 120B** | **Independent Auditor** | Independent end-to-end audit across the full repository (PDPA compliance, secret isolation, anti-hallucination claims, zero shared authorship bias with implementers) | Complete build, test logs from `AI-05`, review sign-offs from `AI-06` & `AI-07` | Independent Audit Report confirming `Verified` vs `Unverified` evidence before final release |

---

## 3. Dependency Graph & Execution Phases

```mermaid
flowchart LR
    P0["Phase 0: Blueprint & Architecture\n(AI-01 Neon, AI-02 Carbon)\n[APPROVED BASELINE v1.2]"] --> P1["Phase 1: Thai NLP Research, Verified Embedding Lock & Live DB Proof\n(AI-02 Carbon, AI-03 Argon, AI-04 Hydrogen, AI-05 Flash)\n[IN PROGRESS]"]
    P1 --> P2["Phase 2: Core Implementation\n(Backend, AI Engine, LIFF/Mobile Web)\n(AI-04 Hydrogen)"]
    P2 --> P3A["Phase 3A: Automated QA & E2E Testing\n(AI-05 Flash)"]
    P2 --> P3B["Phase 3B: Principal Technical & Safety Review\n(AI-06 Opus)"]
    P2 --> P3C["Phase 3C: Thai UX & Code Quality Review\n(AI-07 Sonnet)"]
    P3A --> P4["Phase 4: Independent Audit & Final PM Gate\n(AI-08 GPT-OSS, AI-01 Neon)"]
    P3B --> P4
    P3C --> P4
```

### Critical Blocking Dependencies
1. **Gate 0 → Gate 1:** `AI-01` (Gemini 4 Neon) must complete Round-3 Review of v1.2 and the user must explicitly approve before unlocking `AI-03`–`AI-08`.
2. **Embedding Provider & Vector Dimension Evidence Lock:** No HNSW vector index migration (`0005_vector_hnsw_index.sql`) may be authored until the chosen Embedding Provider, model ID, and verified output dimension are confirmed with documentation/API proof.
3. **Thai NLP Spec Precedes AI Engine Code:** `AI-04` (Gemini 4 Hydrogen) implements `ai-engine/` crisis rules, Thai word segmentation (`search_tokens`), and risk-level thresholds strictly from `AI-03` (Gemini 4 Argon)'s reviewed Thai NLP specification.
4. **Same-Provider LINE Rule:** LINE Messaging API Channel (LINE OA) and LINE Login Channel (LIFF / Mobile Web OIDC) must belong to the same LINE Provider so `webhook.source.userId === id_token.sub`.

---

## 4. Acceptance Criteria & Evidence Gate Policy

**Zero-Hallucination Governance Rule:**  
Static syntax validation (`Gate G-01`) **NEVER** substitutes for live runtime testing (`Gates G-02`–`G-05`). Every gate requires fresh, reproducible command output verified independently by `AI-08` (GPT-OSS 120B) and signed off by `AI-01` (Gemini 4 Neon).

| Gate ID | Deliverable | Mandatory Pass Criteria | Required Proof |
| :--- | :--- | :--- | :--- |
| **G-01** | **Static Contracts & Schema Integrity** | `openapi.yaml` & `internal_ai_contract.schema.json` parse cleanly and cross-match (incl. `assess-checkin`); SQL has 0 unindexed FKs, 100% RLS, Thai `search_tokens` + `pg_trgm`, two-phase PDPA export cleanup, zero assumed embedding dimensions, 8/8 verified model roster | `python tests/validate_foundation.py` (`exit 0`) *(Static only — not runtime proof)* |
| **G-02** | **LINE Webhook & Auth Runtime** | Invalid `X-Line-Signature` → `401`; `events: []` → `200`; duplicate `webhookEventId` inserts `1` row; valid LIFF/Web OIDC token mints Supabase session | Live `pytest tests/security/test_webhook_hmac.py` output (`AI-05`) |
| **G-03** | **Mental-Health Risk & PDPA Guardrails** | Missing consent blocks LLM & returns Consent Flex Card; 13-digit Thai ID & 10-digit phone masked before LLM; crisis phrases return `1323`/`1669` card in `< 20ms` without LLM hallucination; zero medical-diagnosis/superlative claims | Live `pytest tests/ai/test_guardrails.py` output (`AI-05`, audited by `AI-06`/`AI-08`) |
| **G-04** | **Live Supabase RLS & Storage Isolation** | Executed against real Postgres 17 / Supabase: User A JWT reads `0` rows of User B across `profiles`, `user_consents`, `conversations`, `messages`, `wellness_checkins`, `risk_assessments`, `user-media`, and `user-exports`; direct client writes to `wellness_checkins`/`risk_assessments`/`user-exports` and any access to `private.*` fail with `42501` | Live `supabase --workdir database test db` (`pgTAP 22/22`) output (`AI-04`/`AI-05`) |
| **G-05** | **Thai Mobile Responsive Web & LIFF Floor** | `scrollWidth <= innerWidth` at `320px` & `375px`; primary CTA `>= 48px`; `<input>` `>= 16px`; Thai body `line-height >= 1.65`; contrast `>= 4.5:1`; non-diagnostic disclaimer & `1323` quick help visible | Playwright `320px/375px/768px/1280px` report (`AI-05`, reviewed by `AI-07`) |

---

## 5. Change Control Protocol
Any modification to schema tables, API endpoints, safety escalation thresholds, or third-party providers requires:
1. Architect (`AI-02` Gemini 4 Carbon) impact analysis across `docs/ARCHITECTURE_SPEC.md`, `docs/openapi.yaml`, `docs/internal_ai_contract.schema.json`, and `database/migrations/`.
2. Principal Review (`AI-06` Claude Opus 5.5) for high-risk safety/schema changes.
3. PM (`AI-01` Gemini 4 Neon) verification and explicit user approval before updating downstream services.
4. Dated entry appended to `.unslop/brief.md` §7 (`Decision Log`).
