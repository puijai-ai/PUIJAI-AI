# PUIJAI — PostgreSQL 17 + `pgvector` `halfvec(1024)` HNSW Runtime Test Results

> **Document Status:** `DRAFT — PHASE 1 LIVE ISOLATED RUNTIME REPORT (AI-02 Gemini 4 Carbon), OVERALL STATUS: COMPLETE (TEST ENVIRONMENT ONLY — NOT PRODUCTION APPROVED)`  
> **Governance & Safety Declaration:**
> - **Test Environment Scope Only:** Executed strictly inside an ephemeral Portable PostgreSQL `17.4` + `pgvector 0.8.7` instance staged in `E:\PUIJAI-AI\.cache\pg17_portable\` bound only to `127.0.0.1:54332` and **shut down cleanly (`Port_54332_Listening=False`)** after log capture.
> - **Zero System / Production Impact:** `0` files installed on Drive `C:` (`1.219 GB` before -> `1.218 GB` after), `0` Docker Desktop installations, `0` Windows Registry or OS setting edits, `0` connections to Production, and **`0` files named `0005*` created in `database/migrations/`**.
> - **100% Synthetic Data:** All `10,000` records and `30` query vectors were generated deterministically (`setseed(0.20261126)`) with **zero PII and zero real user chat transcripts**.

---

## 1. Step-by-Step Execution Status (`Steps 1–10` — `VERIFIED` vs. `UNVERIFIED`)

| Step | Task Description | Status | Evidence Source |
| :---: | :--- | :---: | :--- |
| **1** | Re-verify Drive `E:` (`51.93 GB` free) and Physical RAM (`5,261.3 MB` free) before download | **`VERIFIED`** | [portable_pg17_lifecycle.json](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/portable_pg17_lifecycle.json) |
| **2** | Verify official EDB PostgreSQL `17.4` Windows x64 binaries & `pgvector 0.8.7` (`PG17` ABI) compatibility (`conda-forge` `pgvector` rejected due to `libpq <17` pin) | **`VERIFIED`** | PE inspection (`KERNEL32.dll`, `postgres.exe`) & `CREATE EXTENSION` |
| **3** | Verify download & extracted disk footprint (`301.30 MiB` EDB zip + `170.6 KiB` `pgvector` zip; `< 0.5 GB` extracted `bin/lib/share` on `E:`) | **`VERIFIED`** | [provision_and_run_portable_pg17.py](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/provision_and_run_portable_pg17.py) |
| **4** | Confirm zero Drive `C:` prerequisites (`vcruntime140.dll` `v14.51.36231.0` already in `System32`; `TEMP`/`TMP`/`APPDATA` isolated on `E:`) | **`VERIFIED`** | `c_free_gb_before: 1.219` -> `c_free_gb_after: 1.218` |
| **5** | Stage Portable PostgreSQL `17.4` + `pgvector 0.8.7` strictly in `E:\PUIJAI-AI\.cache\pg17_portable\` | **`VERIFIED`** | `E:\PUIJAI-AI\.cache\pg17_portable\pgsql\` (gitignored) |
| **6** | Verify runtime versions: `PostgreSQL 17.4 on x86_64-windows` + `vector 0.8.7` + `pg_trgm 1.6` in schema `extensions` | **`VERIFIED`** | [raw_sql_and_explain.log](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/raw_sql_and_explain.log#L18-L63) |
| **7** | Boot ephemeral test cluster exclusively on `127.0.0.1:54332` (`puijai_hnsw_test`, `~85 MB` total `postgres.exe` RSS) | **`VERIFIED`** | [provision_and_run_portable_pg17.py](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/provision_and_run_portable_pg17.py#L261-L287) |
| **8** | Execute candidate `halfvec(1024)` + HNSW migration, insert `10,000` synthetic records, and run Exact-vs-HNSW benchmark (`EXIT_CODE: 0`) | **`VERIFIED`** | [hnsw_runtime_run.json](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/hnsw_runtime_run.json) |
| **9** | Capture `EXPLAIN (ANALYZE, BUFFERS)`, Recall, Latency `P50/P95`, and `pg_relation_size` | **`VERIFIED`** | [raw_sql_and_explain.log](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/raw_sql_and_explain.log#L346-L581) |
| **10** | Stop ephemeral PostgreSQL cluster (`pg_ctl stop`), remove ephemeral `pgdata_hnsw_test`, confirm `Port_54332_Listening=False` | **`VERIFIED`** | [portable_pg17_lifecycle.json](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/portable_pg17_lifecycle.json) |

---

## 2. Live Storage & HNSW Index Footprint (`10,000` Synthetic `halfvec(1024)` Rows — `[VERIFIED]`)

Measured via PostgreSQL system catalog functions after `INSERT 0 10000` (`26,961.16 ms` total ingest + incremental HNSW + GIN `fts` + GIN `pg_trgm` build, i.e., `~2.70 ms/row`) and `VACUUM ANALYZE` ([raw_sql_and_explain.log](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/raw_sql_and_explain.log#L346-L362)):

| Storage Relation / Component | Exact Bytes (`pg_*_size`) | Pretty Size | Notes |
| :--- | :---: | :---: | :--- |
| **Verified Row Count & Dimensions** | `10,000` rows (`min_dim=1024`, `max_dim=1024`) | — | Enforced by `CHECK (embedding_dimensions = 1024)` & `halfvec(1024)` |
| **Main Table Heap (`pg_relation_size`)** | `11,706,368 bytes` | `11 MB` | Main heap pages (large `halfvec(1024)` & text stored in TOAST) |
| **HNSW Cosine Index (`knowledge_chunks_embedding_hnsw_1024_idx`)** | **`27,320,320 bytes`** | **`26 MB`** (`26.05 MiB`) | `USING hnsw (embedding extensions.halfvec_cosine_ops) WITH (m = 16, ef_construction = 64)` (`~2.73 KB/row`) |
| **Total Relation Size (`pg_total_relation_size`)** | **`74,686,464 bytes`** | **`71 MB`** (`71.23 MiB`) | Includes Main Heap + TOAST + HNSW Index + GIN `fts` + GIN `pg_trgm` + B-tree indexes |

---

## 3. Live `EXPLAIN (ANALYZE, BUFFERS)` Proof (`[VERIFIED: PostgreSQL 17.4]`)

### 3.1 Natural Planner (`enable_seqscan = on`, Default Planner, `hnsw.ef_search = 80`)
PostgreSQL `17.4` **automatically** selects `Index Scan using knowledge_chunks_embedding_hnsw_1024_idx` without disabling `enable_seqscan` ([raw_sql_and_explain.log](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/raw_sql_and_explain.log#L377-L403)):

```text
Limit  (cost=1281.98..1300.05 rows=10 width=24) (actual time=0.481..0.566 rows=10 loops=1)
  Buffers: shared hit=378, local hit=45
  ...
  ->  Index Scan using knowledge_chunks_embedding_hnsw_1024_idx on knowledge_chunks  (cost=1230.23..19306.00 rows=10000 width=24) (actual time=0.480..0.564 rows=10 loops=1)
        Order By: (embedding <=> (InitPlan 2).col1)
        Buffers: shared hit=378, local hit=45
Planning Time: 0.699 ms
Execution Time: 0.749 ms
```

### 3.2 Exact Baseline (`SET LOCAL enable_indexscan = off; SET LOCAL enable_bitmapscan = off;`)
([raw_sql_and_explain.log](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/raw_sql_and_explain.log#L440-L469)):

```text
Limit  (cost=1871.85..1871.87 rows=10 width=24) (actual time=75.611..75.613 rows=10 loops=1)
  Buffers: shared hit=61429, local hit=40002
  ...
  ->  Sort  (cost=1820.10..1845.10 rows=10000 width=24) (actual time=75.610..75.611 rows=10 loops=1)
        Sort Key: ((knowledge_chunks.embedding <=> (InitPlan 2).col1))
        Sort Method: top-N heapsort  Memory: 26kB
        Buffers: shared hit=61429, local hit=40002
        ->  Seq Scan on knowledge_chunks  (cost=0.00..1604.00 rows=10000 width=24) (actual time=0.055..74.681 rows=10000 loops=1)
              Buffers: shared hit=61429, local hit=40002
Planning Time: 0.127 ms
Execution Time: 75.633 ms
```

- **Measured Buffer & Execution Gain (`10,000` rows):** HNSW reduces shared buffer reads by **`162.5x`** (`61,429 -> 378` pages) and single-query execution time by **`101.0x`** (`75.633 ms -> 0.749 ms`).
- **Hybrid RAG Function (`private.match_knowledge_chunks`):** Executed cleanly in `135.296 ms` returning `6` fused RRF rows ([raw_sql_and_explain.log](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/raw_sql_and_explain.log#L407-L428)).

---

## 4. Exact Search vs. HNSW Approximate Search Benchmark (`30` Queries on `10,000` Rows — `[VERIFIED]`)

Measured in-database via `clock_timestamp()` and `percentile_cont(0.50 / 0.95)` ([raw_sql_and_explain.log](file:///e:/PUIJAI-AI/scripts/hnsw_runtime_test/logs/raw_sql_and_explain.log#L574-L581)):

| Search Mode | `hnsw.ef_search` | Queries | Mean `Recall@5` vs Exact | Mean `Recall@10` vs Exact | Latency `P50` (ms) | Latency `P95` (ms) | Latency `Mean` (ms) | Speedup vs Exact (`P50` / `P95`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact_seqscan`** (Ground Truth) | `0` (`off`) | `30` | `1.0000` | `1.0000` | `31.626 ms` | `46.737 ms` | `34.485 ms` | `1.0x / 1.0x` |
| **`hnsw_ann`** | **`40`** | `30` | **`0.9867`** | **`0.9833`** | **`0.227 ms`** | **`0.665 ms`** | **`0.291 ms`** | **`139.3x / 70.3x`** |
| **`hnsw_ann`** | **`80`** | `30` | **`0.9867`** | **`0.9833`** | **`0.323 ms`** | **`0.607 ms`** | **`0.337 ms`** | **`97.9x / 77.0x`** |
| **`hnsw_ann`** | **`120`** | `30` | **`0.9867`** | **`0.9833`** | **`0.304 ms`** | **`0.405 ms`** | **`0.318 ms`** | **`104.0x / 115.4x`** |

- **Pass Criterion Met:** Across all tested `ef_search` settings (`40`, `80`, `120`), HNSW ANN achieves **`Recall@5 = 0.9867` (`98.67%`)** and **`Recall@10 = 0.9833` (`98.33%`)** against Exact KNN (`>= 0.98` target met) at **sub-millisecond SQL `P95` latency (`0.405–0.665 ms`)**.

---

## 5. Critical SQL Bug Discovered & Fixed via Live Runtime Testing (`[VERIFIED]`)

1. **`CREATE FUNCTION ... SET search_path` Quoting Bug Caught on PostgreSQL 17.4:**
   - During the initial live run, `set search_path = 'extensions, pg_catalog'` (single-quoted string literal) caused PostgreSQL `17.4` to treat `'extensions, pg_catalog'` as a single literal schema identifier, failing with:
     `ERROR: operator does not exist: extensions.halfvec <=> extensions.halfvec`
   - Changing to unquoted **`set search_path = extensions, pg_catalog`** resolved `<=>`, `similarity()`, and `vector_dims()` cleanly (`EXIT_CODE: 0`). This fix has been incorporated into the draft specification in [EMBEDDING_HNSW_MIGRATION_PLAN.md](file:///e:/PUIJAI-AI/docs/EMBEDDING_HNSW_MIGRATION_PLAN.md#L90) so that once `AI-01` approves `0005_vector_hnsw_index.sql`, `CREATE OR REPLACE FUNCTION private.match_knowledge_chunks` will replace the Phase 0 `0003` definition cleanly.
2. **Trigram GIN Index Optimization Note for `lexical_candidates`:**
   - In `match_knowledge_chunks`, `extensions.similarity(kc.content, query_text) >= 0.15` evaluates similarity row-by-row (`135.3 ms` at `10,000` rows). Pairing `set pg_trgm.similarity_threshold = 0.15;` with `kc.content operator(extensions.%) query_text` in a future revision allows PostgreSQL to use `knowledge_chunks_content_trgm_idx` (GIN) directly for sub-`5 ms` hybrid queries.

---

## 6. Remaining `UNVERIFIED` Items & Governance Boundary

- **Verified (`VERIFIED`):** Standalone PostgreSQL `17.4` + `pgvector 0.8.7` + `extensions.halfvec(1024)` + `halfvec_cosine_ops` HNSW index creation, `10,000`-row synthetic load, `26.05 MiB` HNSW index size, `EXPLAIN (ANALYZE, BUFFERS)` `Index Scan` proof, `0.9867` `Recall@5` / `0.9833` `Recall@10`, and `0.405–0.665 ms` `P95` SQL latency.
- **Unverified (`UNVERIFIED — OUT OF CURRENT SCOPE`):**
  - Full Supabase stack `pgTAP` RLS & Storage isolation runtime tests (`T-DB-03` `22/22` assertions requiring GoTrue `auth.users`, `storage.objects`, `pgmq`, and `pgTAP` via Docker/Supabase CLI).
  - Production migration file `database/migrations/0005_vector_hnsw_index.sql` (**NOT CREATED** and **NOT DEPLOYED** — awaiting `AI-01` PM & User Production Approval).
