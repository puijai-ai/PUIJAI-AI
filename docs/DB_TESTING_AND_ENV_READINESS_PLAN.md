    # PUIJAI — PostgreSQL / Supabase & `pgTAP` Test Readiness Plan

> **Document Status:** `DRAFT — PHASE 1 DELIVERABLE (AI-04 Gemini 4 Hydrogen & AI-05 Gemini 3.8 Flash), PENDING PM REVIEW & USER APPROVAL`  
> **Production Safety Rule:** **ZERO migrations have been or will be executed against any Supabase Production project.** All Phase 1 database tests must run exclusively in an ephemeral Local Docker environment or a dedicated Isolated Throwaway Test Project.

---

## Part 1: Local Environment & Tooling Audit (`AI-04 Gemini 4 Hydrogen`)

Executed read-only command inspection on workspace host (`Windows`, `2026-11-26`):

| Tool                   | Status (`Verified`) | Detected Path / Version                                      | Role in DB & `pgTAP` Testing                                                |
| :--------------------- | :-----------------: | :----------------------------------------------------------- | :-------------------------------------------------------------------------- |
| `git`                  |    **Installed**    | `D:\Git\cmd\git.exe` (`2.56.1.windows.1`)                    | Version control & diff verification                                         |
| `python` / `pip`       |    **Installed**    | `C:\Python314\python.exe` (`3.14.0`)                         | Runs `validate_foundation.py`, `validate_phase1_assets.py`, future `pytest` |
| `node` / `npm` / `npx` |    **Installed**    | `C:\Program Files\nodejs\node.exe` (`v25.6.1`, `npm 11.9.0`) | Can invoke `npx supabase` without global binary install                     |
| `wsl`                  |    **Installed**    | `C:\WINDOWS\system32\wsl.exe`                                | Required backend for Docker Desktop on Windows                              |
| `winget` / `choco`     |    **Installed**    | Windows Package Manager / Chocolatey                         | Can install Docker Desktop / PostgreSQL client cleanly if approved          |
| `docker`               |     **MISSING**     | Not on `PATH`                                                | **Blocker for Local Supabase (`supabase start`)**                           |
| `supabase` CLI         |     **MISSING**     | Not on `PATH` (workaround: `npx supabase`)                   | Runs `--workdir database db reset`, `test db`, `db advisors`                |
| `psql`                 |     **MISSING**     | Not on `PATH`                                                | Direct PostgreSQL SQL verification client                                   |

---

## Part 2: Safe Isolated Database Testing Paths (`AI-04` Proposals — Zero Production Impact)

### Path A (Recommended): Local Ephemeral Supabase via Docker Desktop + `npx supabase`

- **Why Recommended:** 100% offline/local, zero risk of touching any cloud project, zero cost, full parity with Supabase Postgres 17 + `pgvector` + `pg_trgm` + `pgmq` + GoTrue `auth.users` + `storage.objects` + `pgTAP`.
- **Prerequisites (User Approval Required to Install):**
  1. Install Docker Desktop (WSL 2 backend): `winget install -e --id Docker.DockerDesktop` (and start Docker engine).
  2. Run Supabase CLI via `npx` (zero global pollution) pointed strictly at `--workdir database`:
     ```powershell
     npx supabase@latest --workdir database start
     npx supabase@latest --workdir database db reset
     npx supabase@latest --workdir database test db
     npx supabase@latest --workdir database db advisors
     ```
- **Cleanup:** `npx supabase@latest --workdir database stop --no-backup` tears down ephemeral containers cleanly.

### Path B (Fallback If Docker Cannot Be Installed): Isolated Cloud Test Project (`puijai-test-isolated`)

- **Strict Isolation Guardrails:**
  1. Create a **brand-new, dedicated throwaway Supabase project** named `puijai-test-isolated` (separate project ref from any future Production/Staging project).
  2. Never load real user PII or production credentials; use synthetic seed data only.
  3. Verify `project_ref` explicitly before executing migrations (`0001`–`0004`), run `rls_isolation.test.sql` inside a `BEGIN ... ROLLBACK` transaction (zero persisted test rows), run `get_advisors`, and delete/pause the test project when done.

---

## Part 3: Gate `G-04` Live Runtime Verification Matrix (`AI-05 Gemini 3.8 Flash`)

Once the user approves **Path A** or **Path B**, `AI-05` will execute and capture raw stdout logs for all 6 live runtime suites (strictly separated from Static Validation `Gate G-01`):

| Test Suite                                                 | Live Verification Target                                                                                             | Pass Criterion (Evidence Required)                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| :--------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **T-DB-01: Clean Migration & Extensions**                  | Apply `0001`–`0004` on empty Postgres 17                                                                             | `0` SQL errors; `pg_extension` shows `vector`, `pg_trgm`, `pgmq`; `pgmq.list_queues()` lists `line_inbound_events` and `line_inbound_dlq`                                                                                                                                                                                                                                                                                                                                                        |
| **T-DB-02: Schema, FK Index & Security Advisors**          | Query `pg_constraint` for unindexed FKs + run `supabase db advisors`                                                 | `0` unindexed FK rows; `0` critical/error security advisor warnings (RLS enabled on all `14` tables)                                                                                                                                                                                                                                                                                                                                                                                             |
| **T-DB-03: `pgTAP` RLS & Storage Isolation (`Gate G-04`)** | Run `database/tests/rls_isolation.test.sql`                                                                          | **`22/22` `ok`** — User 1 reads `0` rows of User 2 across `profiles`, `user_consents`, `conversations`, `messages`, `wellness_checkins`, `risk_assessments`, `user-media`, `user-exports`; direct writes to `wellness_checkins`, `risk_assessments`, `user-exports`, and all reads on `private.*` raise `42501`; `anon` sees `0` private records                                                                                                                                                 |
| **T-DB-04: Thai Hybrid RAG Live Query Proof**              | Seed 2 synthetic published Thai chunks (`search_tokens` segmented) + call `private.match_knowledge_chunks()`         | Returns expected Thai chunk for both tokenized FTS query AND unsegmented Thai trigram substring query; draft/retired docs return `0` rows; mismatched vector dimensions safely filtered without SQL crash                                                                                                                                                                                                                                                                                        |
| **T-DB-05: C-1 Two-Phase PDPA Export Cleanup Proof**       | Insert expired `private.data_exports` row (`expires_at = now() - interval '1 hour'`, `storage_path = 'u1/exp.json'`) | (1) `purge_expired_operational_data()` sets `status = 'expired'`, `storage_cleanup_status = 'pending'`, **`storage_path` stays non-null**; (2) 5 calls to `record_data_export_cleanup_failure()` increment `cleanup_retry_count = 5`, set `storage_cleanup_status = 'failed'`, and insert `pdpa_export_storage_cleanup_failed` into `private.audit_logs`; (3) `mark_data_export_storage_deleted()` sets `storage_path = null`, `storage_cleanup_status = 'deleted'`, `cleaned_up_at IS NOT NULL` |
| **T-DB-06: Profile Trigger & Pooler Safety**               | Run `UPDATE public.profiles SET display_name = ...` as `authenticated` via Transaction Pooler                        | `updated_at` advances via `private.touch_updated_at()` with zero permission error; transaction-mode pooled queries succeed without prepared-statement conflict                                                                                                                                                                                                                                                                                                                                   |
