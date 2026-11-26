# PUIJAI — PostgreSQL 17 + `pgvector` `halfvec(1024)` HNSW Runtime Test Results

> **Document Status:** `DRAFT — PHASE 1 RUNTIME EXECUTION REPORT (AI-02 Gemini 4 Carbon), OVERALL STATUS: BLOCKED — PENDING AI-01 & USER ENVIRONMENT UNBLOCK APPROVAL`  
> **Zero-Hallucination & Production Safety Declaration:**
> - **Overall Execution Status:** **`BLOCKED`** (`BENCH_EXIT=2` from `scripts/hnsw_runtime_test/run_hnsw_runtime_benchmark.py`)
> - **ZERO Docker / OS modifications** were performed during this check.
> - **ZERO files named `0005*` or `*hnsw*` were created in `database/migrations/`**, and **ZERO connections were made to Production**.
> - **ZERO runtime benchmark numbers or `EXPLAIN (ANALYZE, BUFFERS)` plans were fabricated.** Static harness checks are strictly separated from live PostgreSQL 17 execution below.

---

## 1. Verified Environment Audit (`Tasks 1 & 2` — `[VERIFIED: env_preflight_probe.json]`)

Executed read-only host inspection via [env_preflight.py](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/env_preflight.py) on `2026-11-26T13:36:10Z`:

| Check Category | Measured Value `[VERIFIED]` | Requirement for Safe Local Postgres 17 HNSW Test | Verdict |
| :--- | :--- | :--- | :---: |
| **OS & CPU** | `Windows 11 Build 26300` (`12` logical cores), `Python 3.14.0` | `x86_64` host | **PASS** |
| **Physical RAM** | `15.31 GB` total / **`~4.95 GB` (`5,064.5 MB`) available** | `>= 1.0 GB` for standalone Postgres 17 (`512 MB` `maintenance_work_mem`) | **PASS** |
| **Windows Commit Headroom** | `16.46 GB` (`16,852.5 MB`) total / **`~1.64 GB` (`1,677.5 MB`) free commit** | Tight for full Docker/Supabase stack; adequate for standalone Postgres 17 | **CAUTION** |
| **Drive `C:` Free Space** | **`1.25 GB` FREE** (`229.93 GB` used) | `>= 12.0 GB` required if using default Docker Desktop or `C:`-backed WSL 2 | **CRITICAL BLOCKER** |
| **Drive `E:` Free Space** | **`51.93 GB` FREE** (`4.75 GB` used) | `>= 4.0 GB` for isolated `10,000`-row `halfvec(1024)` test DB | **PASS (`E:` READY)** |
| **PostgreSQL Binaries** | `postgres=MISSING`, `psql=MISSING`, `initdb=MISSING`, `pg_ctl=MISSING` | PostgreSQL `17` server & `psql` client | **BLOCKER (`MISSING`)** |
| **Container Engines** | `docker=MISSING`, `podman=MISSING`, `supabase=MISSING` | Container runtime or standalone Postgres 17 | **BLOCKER (`MISSING`)** |
| **Python DB Drivers** | `psycopg=MISSING`, `psycopg2=MISSING`, `asyncpg=MISSING`, `pgvector=MISSING` | `psql` CLI or Python DB-API driver | **BLOCKER (`MISSING`)** |
| **WSL 2 Virtual Disks (`Lxss`)** | `PCMClawUbuntu` (`C:\ProgramData\...`) & `podman-machine-default` (`C:\Users\USER\.local\...`) — **both Stopped on Drive `C:`** | Must NOT expand VHDX on `1.25 GB` free `C:` drive | **CRITICAL BLOCKER** |

**Evidence Logs:**
- [env_preflight_probe.json](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/env_preflight_probe.json)
- [env_preflight_probe.log](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/env_preflight_probe.log)
- [hnsw_runtime_run.json](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/hnsw_runtime_run.json)
- [raw_sql_and_explain.log](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/raw_sql_and_explain.log)

---

## 2. Task-by-Task Status Matrix (`VERIFIED` vs. `UNVERIFIED / BLOCKED`)

| Task | Description | Status | Evidence / Blocker Detail |
| :---: | :--- | :---: | :--- |
| **1** | Inspect current Environment without installing Docker or changing OS | **`VERIFIED`** | Read-only probe completed; `0` packages installed, `0` OS changes made |
| **2** | Check PostgreSQL, `pgvector`, RAM, and Drive `C:` / `E:` | **`VERIFIED`** | Logged in `env_preflight_probe.json` (`C:` `1.25 GB` free, `E:` `51.93 GB` free, `postgres`/`docker` `MISSING`) |
| **3** | Create Isolated Test Database (synthetic data only) | **`BLOCKED`** | Halted cleanly per rule: no PostgreSQL 17 or Docker runtime installed on host |
| **4** | Test `CREATE EXTENSION vector` and verify `extversion` | **`UNVERIFIED (BLOCKED)`** | SQL scripted in [01_isolated_hnsw_setup_and_verify.sql](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/sql/01_isolated_hnsw_setup_and_verify.sql#L14-L39); awaiting Postgres 17 runtime |
| **5** | Test migration for `halfvec(1024)` & HNSW `halfvec_cosine_ops` | **`UNVERIFIED (BLOCKED)`** | Isolated SQL scripted (`L87-L218`); static syntax/alignment checked, **not** executed on live DB |
| **6** | Insert `>= 10,000` synthetic records (`0` PII) | **`UNVERIFIED (BLOCKED)`** | Deterministic `10,000`-row generator (`setseed(0.20261126)`) scripted (`L223-L286`); `0` rows inserted at runtime |
| **7** | Benchmark Exact Search vs. HNSW Approximate Search (`ef_search = 40, 80, 120`) | **`UNVERIFIED (BLOCKED)`** | `30`-query Exact (`enable_indexscan=off`) vs. HNSW SQL benchmark scripted (`L337-L423`) |
| **8** | Measure Recall, Latency `P50/P95`, Execution Plan, and Index Size | **`UNVERIFIED (BLOCKED)`** | See empty runtime ledger in Section 3 (zero fabricated metrics) |
| **9** | Confirm HNSW Index usage via `EXPLAIN (ANALYZE, BUFFERS)` | **`UNVERIFIED (BLOCKED)`** | Scripted (`L311-L334`); not yet executed on live PostgreSQL 17 |
| **10** | Verify via SQL and record reproducible logs | **`PARTIAL (BLOCKED)`** | Reproducible harness + preflight blocker logs recorded; live SQL output pending runtime |

---

## 3. Runtime Benchmark Ledger (Strictly Unfilled — Zero Invented Metrics)

| Runtime Mode | `hnsw.ef_search` | Synthetic Rows | `Recall@5` vs Exact | `Recall@10` vs Exact | SQL `P50` (ms) | SQL `P95` (ms) | `EXPLAIN (ANALYZE, BUFFERS)` Plan Node | Measured `pg_relation_size` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `exact_seqscan` | `N/A` (`enable_indexscan=off`) | `BLOCKED (0 run)` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` |
| `hnsw_ann` | `40` | `BLOCKED (0 run)` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` |
| `hnsw_ann` | `80` | `BLOCKED (0 run)` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` |
| `hnsw_ann` | `120` | `BLOCKED (0 run)` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` | `[UNVERIFIED — BLOCKED]` |

---

## 4. Safe Remediation Options to Unblock Runtime Execution (Awaiting `AI-01` & User Approval)

Because Drive `C:` has only **`1.25 GB` free**, **any** unblocking path MUST place binaries and data exclusively on **Drive `E:` (`51.93 GB` free)**:

1. **Option A — Portable Standalone PostgreSQL 17 + `pgvector` on Drive `E:` (Recommended Fastest & Lowest-Impact Path for HNSW Proof):**
   - Download official EnterpriseDB PostgreSQL 17 Windows `.zip` archive + compiled `pgvector >= 0.7.0` release exclusively into `E:\PUIJAI-AI\.cache\pg17_portable\` (`~350 MB` on `E:`, **`0 bytes` on `C:`**, **`~250 MB` RAM**, zero Windows Registry changes, zero Windows reboot, zero WSL VHDX risk).
   - Run `initdb -D E:\PUIJAI-AI\.cache\pgdata_hnsw_test`, start ephemeral `pg_ctl` on `127.0.0.1:54332`, execute `python scripts/hnsw_runtime_test/run_hnsw_runtime_benchmark.py` (`10,000` synthetic rows + `EXPLAIN (ANALYZE, BUFFERS)`), and stop the ephemeral server immediately after capturing logs.
2. **Option B — Docker Desktop Redirected to Drive `E:` (`Path A` Full Supabase Stack):**
   - Follow [LOCAL_SUPABASE_DOCKER_RUNBOOK.md](file:///e:/PUIJAI-AI/docs/LOCAL_SUPABASE_DOCKER_RUNBOOK.md) (`--installation-dir="E:\Docker" --wsl-default-data-root="E:\DockerData"` + `%USERPROFILE%\.wslconfig` `memory=4GB`), requiring Administrator UAC approval, `~12–15 GB` on `E:`, and 1 Windows restart (also unlocks `pgTAP` RLS `T-DB-03`).

> **Governance Gate:** `AI-02` awaits explicit authorization from `AI-01` (PM) and the User before provisioning Option A or Option B, and before creating `database/migrations/0005_vector_hnsw_index.sql`.
