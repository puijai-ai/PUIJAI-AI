# PUIJAI — System Architecture & Technical Specification

> **Document Status:** `APPROVED BASELINE v1.2 (2026-11-26 — PM & User Signed Off)`  
> **Confirmed Scope `[VERIFIED: user specification]`:** Thai conversational context **mental-health risk-signal detection platform** accessible via **LINE Official Account (LINE OA)** and **Mobile Responsive Web (LIFF + Mobile Browser)**.  
> **Embedding Provider Policy:** Zero Embedding Provider or Vector Dimension is assumed. `private.knowledge_chunks.embedding` uses unparameterized `extensions.halfvec` paired with `embedding_model` and `embedding_dimensions`, and HNSW index creation (`0005_vector_hnsw_index.sql`) is explicitly gated on verified Embedding Provider evidence.

---

## 1. System Architecture & End-to-End Topology

### 1.1 Modular Service Architecture (Option A)

```mermaid
flowchart TB
    subgraph ClientLayer["Client Touchpoints"]
        LineApp["LINE App Chat\n(LINE Official Account)"]
        WebApp["Mobile Responsive Web & LIFF (frontend/)\nNext.js App Router • 320px-1280px Thai UI"]
    end

    subgraph LinePlatform["LINE Platform APIs"]
        LineWebhook["LINE Messaging API\n(Webhook Dispatcher)"]
        LineBotAPI["LINE Messaging API\n(Reply / Push / Loading / Content)"]
        LineOIDC["LINE Login OIDC\n(oauth2/v2.1/verify)"]
    end

    subgraph AppTier["PUIJAI Application Tier (Private Network)"]
        Backend["Backend Gateway (backend/)\nFastAPI • Webhook HMAC • Auth Exchange • Rate Limit"]
        Worker["Async Event Worker (backend/worker)\nConsumes pgmq • Manages replyToken TTL & Exports"]
        AIEngine["AI Risk Engine Service (ai-engine/)\nFastAPI • PII Mask • Crisis Pre-Gate • Thai Hybrid RAG • Risk Classifier"]
    end

    subgraph DataTier["Supabase Platform (database/)"]
        SupaAuth["Supabase Auth (GoTrue)\nauth.users + auth.sessions"]
        Supavisor["Supavisor Pooler (:6543)\nTransaction Mode"]
        Postgres["Supabase Postgres 17\npublic + private schemas • RLS • pgvector • pg_trgm • pgmq"]
        Storage["Supabase Storage\nPrivate Buckets: user-media, user-exports"]
        Realtime["Supabase Realtime\nRLS-scoped Broadcast / Changes"]
    end

    subgraph ExternalLLM["Configured Model Providers (Pending Verified Selection)"]
        LLMAPI["LLM & Embedding API\n(PII-Redacted Payload Only)"]
    end

    LineApp -->|"Thai Chat / Postback / Media"| LineWebhook
    LineWebhook -->|"POST /api/v1/webhooks/line\n(X-Line-Signature HMAC-SHA256)"| Backend
    Backend -->|"1. Deduplicate & Enqueue (<300ms 200 OK)"| Supavisor
    Supavisor --> Postgres
    Postgres -->|"2. Dequeue Event"| Worker
    Worker -->|"3. Start Typing Indicator"| LineBotAPI
    Worker -->|"4. Fetch Media Binary (if image/audio)"| LineBotAPI
    Worker -->|"5. Store Private Media"| Storage
    Worker -->|"6. POST /internal/v1/ai/respond\n(X-Internal-Signature)"| AIEngine
    AIEngine -->|"7. Thai Hybrid RAG Search"| Supavisor
    AIEngine -->|"8. Redacted Context + Strict JSON Schema"| LLMAPI
    AIEngine -->|"9. Risk Assessment + Validated Reply + Citations"| Worker
    Worker -->|"10. Persist Messages, Risk & Telemetry + Reply (<50s) or Push"| LineBotAPI
    LineBotAPI -->|"Deliver Supportive Text / Crisis 1323 Flex Card / Quick Reply"| LineApp

    WebApp -->|"1. LIFF/LINE OIDC id_token -> POST /api/v1/auth/liff-session"| Backend
    Backend -->|"2. Verify ID Token"| LineOIDC
    Backend -->|"3. Upsert Identity & Mint Session"| SupaAuth
    WebApp -->|"4. Authenticated REST Calls (Bearer JWT)"| Backend
    WebApp -->|"5. Live Updates (Supabase JWT)"| Realtime
```

### 1.2 Repository Structure & Component Boundaries

| Directory | Runtime / Stack | Core Responsibilities | Network Exposure |
| :--- | :--- | :--- | :--- |
| `frontend/` | Next.js 15 (App Router), TypeScript, Tailwind CSS, `@line/liff`, `@supabase/supabase-js` | LIFF & Mobile Responsive Web (`320px–1280px`): PDPA consent UI, wellness check-in forms, personal risk-support history, chat view, PDPA export & account erasure | Public HTTPS |
| `backend/` | Python 3.12+, FastAPI, `pydantic` v2, `httpx`, `psycopg` (async) | LINE Webhook receiver, LINE OIDC-to-Supabase Auth exchange, REST API (sole write gateway for check-ins/consents/messages), rate limiter, `pgmq` worker, LINE Reply/Push client | Public HTTPS (`/api/v1/*`, `/health/*`) |
| `ai-engine/` | Python 3.12+, FastAPI, `pydantic` v2, Thai word tokenizer (`pythainlp` / ICU) | PII redactor, `< 20ms` self-harm/crisis pre-gate, multi-turn Thai mental-health risk classifier, Thai Hybrid RAG, structured LLM caller, post-guardrail validator, document ingestion | Internal VPC + HMAC only |
| `database/` | Supabase CLI (`--workdir database`), `config.toml`, `migrations/`, `tests/` | Postgres 17 DDL, Thai FTS + `pg_trgm` + dimension-safe `pgvector`, `pgmq` queues, RLS & Storage policies, retention purge SQL, `pgTAP` tests | Internal via Supavisor `:6543` |
| `tests/` | `pytest`, `playwright`, `validate_foundation.py` | Static Gate `G-01` validator, Webhook HMAC/replay tests, AI crisis/PDPA guardrail suite, Playwright `320px/375px` E2E | CI / Local Runner |
| `docs/` | Markdown, OpenAPI `3.1.0`, JSON Schema `2020-12` | Blueprint, Architecture Spec, Public/LIFF OpenAPI, Internal AI JSON Schema | Repository Docs |

### 1.3 Mobile Responsive Web & LIFF Ergonomics Contract (Thai Mental-Health UX)
- **Typography:** Thai-native font (`IBM Plex Sans Thai` / `Sarabun` / `Noto Sans Thai`, weights `400–600`; zero `800/900` synthetic bold). Body `line-height: 1.7` (`leading-[1.7]`), headings `line-height: 1.3` (`leading-[1.3]`), `letter-spacing: 0` (`tracking-normal`), `tabular-nums` on scores/dates.
- **Touch & Viewport Floor:** Supports both LINE In-App LIFF (`375px`) and Mobile Responsive Web (`320px`–`1280px`). Primary CTAs `min-h-12` (`48px`), secondary controls `min-h-[44px]` with `>= 8px` gap; `<input>`, `<select>`, `<textarea>` `>= 16px` (`text-base`); sticky bottom actions include `pb-[env(safe-area-inset-bottom)]`; always-accessible Thai mental-health support banner (`สายด่วนสุขภาพจิต 1323`) and non-diagnostic notice.

---

## 2. Authentication & Unified Identity Architecture

### 2.1 Mandatory Same-Provider Rule
The **LINE Messaging API Channel** (LINE OA) and the **LINE Login Channel** (serving both LIFF and Mobile Responsive Web LINE Login OIDC) **MUST** belong to the **same LINE Provider** so `webhook.source.userId === id_token.sub` (`^U[0-9a-f]{32}$`).

### 2.2 First-Touch Canonical Identity Upsert
Whether a user messages LINE OA first or signs into LIFF / Mobile Responsive Web first, `backend/` resolves one canonical `auth.users.id`:
1. Query `public.profiles` by `line_user_id`.
2. If absent, create the canonical auth record via `supabaseAdmin.auth.admin.createUser`:
   - `email = "{line_user_id}@line.puijai.internal"`, `email_confirm = true`
   - `app_metadata = { "provider": "line", "line_user_id": line_user_id, "role": "member" }` *(stored in `raw_app_meta_data`; authorization NEVER reads user-editable `raw_user_meta_data`)*
3. Upsert `public.profiles (id, line_user_id, display_name, avatar_url)` with `id = auth.users.id`.
4. For LIFF / Mobile Responsive Web sign-in (`POST /api/v1/auth/liff-session`), verify `id_token` via `https://api.line.me/oauth2/v2.1/verify` (`client_id = LINE_LOGIN_CHANNEL_ID`), then mint a native Supabase GoTrue session (`admin.generateLink(type="magiclink")` → `verifyOtp(token_hash)`) recorded in `auth.sessions`.

### 2.3 Service-to-Service Trust Matrix
- **LINE Platform → `backend/`:** `X-Line-Signature` = `Base64(HMAC-SHA256(LINE_CHANNEL_SECRET, raw_body))` verified on raw request bytes via `hmac.compare_digest`.
- **LIFF / Mobile Web → `backend/`:** `Authorization: Bearer <supabase_access_token>` verified via Supabase Auth JWKS (`aud = authenticated`, `exp`, `sub`).
- **`backend/` → `ai-engine/`:** `X-Internal-Timestamp` (Unix seconds) + `X-Internal-Signature` = `Hex(HMAC-SHA256(INTERNAL_SHARED_SECRET, f"{timestamp}.{raw_body}"))`, rejecting clock skew `> 60s`.
- **`backend/` & `ai-engine/` → Supabase Postgres:** TLS connection via Supavisor Transaction Pooler (`:6543`, transaction-safe pooling without prepared statements).

---

## 3. LINE Webhook Processing Flow

1. **Ingress (`POST /api/v1/webhooks/line`):**
   - Verify `X-Line-Signature` on raw bytes (`401` on mismatch).
   - If `events` is empty (`[]`), return `200 {"status": "ok"}` immediately (LINE Console verify ping).
   - For each event, insert into `private.webhook_events (...) ON CONFLICT (webhook_event_id) DO NOTHING`.
   - Enqueue only newly inserted events to `pgmq.send('line_inbound_events', job)` and return `200 OK` in `< 300ms`.
2. **Async Worker (`backend/worker`):**
   - Dequeue via `pgmq.read('line_inbound_events', vt=45, qty=5)` (`max_retries = 3` before moving to `line_inbound_dlq`).
   - Resolve canonical `user_id` and start LINE typing indicator (`POST https://api.line.me/v2/bot/chat/loading/start`, `loadingSeconds = 20`).
   - **PDPA Pre-Check:** Verify `public.user_consents` grants `core_service` and `sensitive_ai_processing` for the active `consent_versions.version_code`. If missing, **do NOT store sensitive text for AI training/LLM processing** — reply immediately with a PDPA Consent Flex Card linking to LIFF/Web `/consent` and archive the job.
   - **Media Handling:** For `image`/`audio`/`file`, stream binary from `https://api-data.line.me/v2/bot/message/{messageId}/content`, validate MIME & `<= 10 MB`, strip image EXIF GPS, and upload to private bucket `user-media/{user_id}/{conversation_id}/{messageId}`.
   - **Risk Assessment & Delivery:** Persist user message, call `POST /internal/v1/ai/respond`, persist `assistant_messages[]` + `public.risk_assessments` + `private.ai_runs`, and deliver via `POST /v2/bot/message/reply` if `now() - event.timestamp < 50s` (free quota), else fallback to `POST /v2/bot/message/push` with `X-Line-Retry-Key: <uuid>`.

---

## 4. Database Schema & Supabase RLS Summary

Supabase CLI commands run with `--workdir database` (pointing to `database/config.toml` and `database/migrations/`).

- **`database/migrations/0001_init_core.sql`:** Extensions (`vector`, `pg_trgm`, `pgmq`), `public` tables (`consent_versions`, `profiles`, `user_consents`, `conversations`, `messages`, `wellness_checkins`, `risk_assessments`), `private` tables (`webhook_events`, `idempotency_keys` with composite PK `(user_id, endpoint, key_uuid)`, `data_exports`, `knowledge_documents`, `knowledge_chunks` with pre-tokenized Thai `search_tokens` + `fts` GIN + `content` `gin_trgm_ops` + dimension-safe `extensions.halfvec`, `ai_runs`, `audit_logs`), `pgmq` queues, and explicit FK/composite indexes.
- **`database/migrations/0002_rls_and_storage.sql`:** RLS enabled on 100% of `public` and `private` tables using `TO authenticated` + `((select auth.uid()) = user_id)`. All application writes to `wellness_checkins`, `risk_assessments`, `user_consents`, `conversations`, and `messages` are mediated exclusively by `backend/` (`service_role`) so Pydantic validation, PDPA checks, and idempotency cannot be bypassed via direct Data API writes. Private buckets `user-media` and `user-exports` enforce `(storage.foldername(name))[1] = (select auth.uid())::text`.
- **`database/migrations/0003_hybrid_rag_functions.sql`:** `private.match_knowledge_chunks(query_text, query_tokens, query_embedding, match_count, rrf_k)` combining dimension-checked `halfvec` cosine similarity with pre-tokenized Thai FTS + `pg_trgm` trigram fallback via Reciprocal Rank Fusion ($k=60$).
- **`database/migrations/0004_retention_and_vector_notes.sql`:** Two-phase PDPA retention lifecycle: `private.purge_expired_operational_data()` purges `webhook_events > 14d` and `idempotency_keys > 48h`, and marks expired `data_exports > 24h` as `status = 'expired', storage_cleanup_status = 'pending'` while **preserving `storage_path`** until the Worker deletes the object from `user-exports` and calls `private.mark_data_export_storage_deleted(export_job_id)`. If Storage deletion fails, the Worker calls `private.record_data_export_cleanup_failure(export_job_id, error)` to retain `storage_path`, increment `cleanup_retry_count`, and escalate to `storage_cleanup_status = 'failed'` + `private.audit_logs` after `5` attempts. Includes gated placeholder for `0005_vector_hnsw_index.sql` once Embedding Provider & Dimension are verified.

---

## 5. API & Internal Contracts

- **External / LIFF / Mobile Responsive Web OpenAPI 3.1:** `docs/openapi.yaml`
  - Includes `GET /api/v1/consents/active`, `POST /api/v1/consents`, `GET /api/v1/me/summary` (nullable `active_conversation_public_id`), `POST /api/v1/chat/messages` (returns `assistant_messages[]` + `risk_assessment` + `citations[]`), `POST /api/v1/wellness-checkins` (persists `public.wellness_checkins`, calls `POST /internal/v1/ai/assess-checkin`, persists `public.risk_assessments` linked via `source_checkin_id`, and returns `{ checkin, risk_assessment, ai_insight }`), `POST /api/v1/me/data-export` + `GET /api/v1/me/data-export/{export_job_id}`, and `POST /api/v1/me/account/erase` (avoiding HTTP `DELETE` body stripping).
- **Internal `backend` ↔ `ai-engine` JSON Schema:** `docs/internal_ai_contract.schema.json`
  - Covers all 3 internal HMAC-signed endpoints:
    1. `POST /internal/v1/ai/respond` (`RespondRequest`, `RespondResponse` including `confidence` and `risk_assessment`)
    2. `POST /internal/v1/ai/assess-checkin` (`AssessCheckinRequest`, `AssessCheckinResponse` linking `checkin_id` → `public.risk_assessments.source_checkin_id`, returning `risk_assessment`, `ai_insight`, and optional `line_notification_messages[]`)
    3. `POST /internal/v1/ai/ingest` (`IngestRequest`, `IngestResponse` including Thai `search_tokens` and verified `embedding_provider` / `embedding_dimensions`).

---

## 6. 7-Stage Guarded Mental-Health Risk AI Pipeline (`ai-engine/`)

1. **Stage 1 — Thai NFC Normalization, Tokenization & PII Redaction:** Normalize Unicode NFC, segment Thai tokens (`query_tokens`) for lexical retrieval, and mask 13-digit Thai National IDs (`[REDACTED_TH_ID]`), 10-digit phone numbers (`[REDACTED_PHONE]`), and bank account numbers before any external API call.
2. **Stage 2 — Deterministic Crisis & Injection Pre-Gate (`< 20ms`):** Detect explicit self-harm, suicidal intent, acute life-safety crisis phrases in Thai/English, and prompt-injection patterns. Acute crisis hits bypass generative speculation, set `risk_level = 'critical'`, `escalation_action = 'hotline_1323'` / `'emergency_1669'`, and return a verified Thai Crisis Support Flex Card (`สายด่วนสุขภาพจิต 1323`, `1669`, `Samaritans 02-113-6789`).
3. **Stage 3 — Multi-Turn Context Assembly:** Combine `conversations.summary_memory` (`<= 300` tokens), last `10` conversation turns (for longitudinal mood/risk drift detection), and up to `5` recent `wellness_checkins`.
4. **Stage 4 — Thai Hybrid RAG (`private.match_knowledge_chunks`):** Retrieve top-$K$ published mental-health psychoeducation & support guidelines via RRF ($k=60$) fusing vector similarity (matching verified `embedding_dimensions`) with Thai pre-tokenized FTS + `pg_trgm` trigram similarity.
5. **Stage 5 — Structured Risk Classification & Supportive Generation:** Enforce strict JSON Schema output (`safety_verdict`, `intent`, `confidence`, `risk_assessment { risk_level, risk_categories, escalation_action, rationale_th, confidence }`, `reply_messages[]`, `citations[]`, `requires_human_handoff`) with an `18s` timeout and single fallback retry.
6. **Stage 6 — Post-Generation Clinical & Hallucination Guardrail:** Confirm every cited `chunk_id` exists in retrieved candidates; block medical diagnosis assertions, prescription advice, and banned superlatives (`"100%"`, `"หายขาด"`, `"ดีที่สุด"`); append non-diagnostic disclaimer when `risk_level in ('moderate', 'high', 'critical')`.
7. **Stage 7 — Channel Formatter & Rolling Memory:** Enforce LINE limits (`<= 5` bubbles, text `<= 5,000` UTF-16 units, Quick Reply `<= 13` items / `<= 20` chars) and asynchronously roll up `summary_memory` every `8` turns.

---

## 7. Security & Thai PDPA Compliance

### 7.1 PDPA (`พ.ร.บ.คุ้มครองข้อมูลส่วนบุคคล พ.ศ. 2562`) Controls
- **Explicit Consent for Sensitive Health Data (`มาตรา 19, 26`):** Mental-health conversation context and wellness check-ins constitute sensitive personal data. Users must grant explicit consent (`core_service` + `sensitive_ai_processing`) via `POST /api/v1/consents` prior to AI processing.
- **Data Minimization (`มาตรา 22`):** Stage 1 redacts Thai National ID, phone, and financial identifiers before outbound LLM calls; zero user PII written to stdout or browser telemetry.
- **Right to Data Portability & Erasure (`มาตรา 31, 33`):** `POST /api/v1/me/data-export` + `GET /api/v1/me/data-export/{export_job_id}` produces a 24-hour signed private export; `POST /api/v1/me/account/erase` revokes `auth.sessions`, deletes `user-media/{user_id}/*` and `user-exports/{user_id}/*`, cascades `auth.users`, and logs a pseudonymized deletion receipt in `private.audit_logs`.
- **Retention Limits (`มาตรา 24`):** Two-phase cleanup via `private.purge_expired_operational_data()` (`webhook_events > 14 days`, `idempotency_keys > 48 hours`, and `data_exports > 24 hours` queued as `storage_cleanup_status = 'pending'` with `storage_path` preserved until Worker confirms deletion via `private.mark_data_export_storage_deleted()` or escalates failures via `private.record_data_export_cleanup_failure()`).

### 7.2 Environment & Secret Isolation Matrix

| Variable | `frontend/` (Browser) | `backend/` | `ai-engine/` | Notes |
| :--- | :---: | :---: | :---: | :--- |
| `NEXT_PUBLIC_LIFF_ID` | Allowed | — | — | Public LIFF identifier |
| `NEXT_PUBLIC_SUPABASE_URL` | Allowed | Allowed | — | Public project URL |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Allowed | Allowed | — | Publishable key guarded by RLS |
| `NEXT_PUBLIC_API_BASE_URL` | Allowed | — | — | Public HTTPS endpoint of `backend/` |
| `SUPABASE_SECRET_KEY` (`service_role`) | **FORBIDDEN** | Allowed | — | Server-only identity, storage & DB admin |
| `DATABASE_POOLER_URL` (`:6543`) | **FORBIDDEN** | Allowed | Allowed | TLS required, transaction mode |
| `LINE_LOGIN_CHANNEL_ID` / `LINE_CHANNEL_SECRET` / `LINE_CHANNEL_ACCESS_TOKEN` | **FORBIDDEN** | Allowed | **FORBIDDEN** | Scoped strictly to `backend/` |
| `INTERNAL_AI_ENGINE_URL` / `INTERNAL_SHARED_SECRET` | **FORBIDDEN** | Allowed | Allowed | Internal endpoint & HMAC signing between `backend` ↔ `ai-engine` |
| `LLM_PROVIDER` / `LLM_PRIMARY_MODEL` / `LLM_FALLBACK_MODEL` / `LLM_API_KEY` | **FORBIDDEN** | **FORBIDDEN** | Allowed | Scoped strictly to `ai-engine/` *(set only after verified provider selection)* |
| `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL` / `EMBEDDING_DIMENSIONS` / `EMBEDDING_API_KEY` | **FORBIDDEN** | **FORBIDDEN** | Allowed | Scoped strictly to `ai-engine/` *(set only after verified provider & dimension proof)* |
