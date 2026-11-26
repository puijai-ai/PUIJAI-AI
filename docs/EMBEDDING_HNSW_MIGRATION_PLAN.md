# PUIJAI — HNSW Vector Index Migration Plan (`DRAFT — NOT DEPLOYED`)

> **Document Status:** `DRAFT — PHASE 1 TECHNICAL SPECIFICATION (AI-02 Gemini 4 Carbon), PENDING AI-01 PM APPROVAL, USER SIGN-OFF & LIVE DB ENVIRONMENT`  
> **Strict Non-Deployment Declaration (Task 5 Rule #5):**
> - **ZERO HNSW migration file (`0005_vector_hnsw_index.sql`) has been created inside `database/migrations/`.**
> - **ZERO HNSW index has been executed or tested on a live PostgreSQL instance** because the local Docker / Supabase database environment is currently unprovisioned (`docker : MISSING`, `psql : MISSING`, `supabase : MISSING` — Drive `C:` has `< 0.2 GB` free).
> - Do **NOT** claim live PostgreSQL index recall, build time, or query latency until executed under `Gate G-04`.

---

## 1. PostgreSQL & `pgvector` Technical Constraints (`[VERIFIED: Official Specs & Config]`)

1. **Target Database Version (`database/config.toml`):** PostgreSQL **`17`** (`major_version = 17`) with `vector` extension installed in schema `extensions` (`0001_init_core.sql:13`).
2. **Column Definition in `0001_init_core.sql` (`L251-L263`):**
   - `private.knowledge_chunks.embedding` is declared as unparameterized `extensions.halfvec not null` guarded by `check (extensions.vector_dims(embedding) = embedding_dimensions)`.
   - `private.knowledge_chunks.embedding_dimensions` is indexed via `knowledge_chunks_embedding_dims_idx`.
3. **`pgvector` Indexing Limits (`pgvector >= 0.7.0`):**
   - `extensions.vector` (float32, 4 bytes/dim): HNSW max **`2,000` dimensions**.
   - `extensions.halfvec` (float16, 2 bytes/dim): HNSW max **`4,000` dimensions** (~50% lower RAM and disk footprint than float32).
   - **Expression Partial HNSW Index Requirement:** Because `private.knowledge_chunks.embedding` is unparameterized `extensions.halfvec`, PostgreSQL `pgvector` requires casting to the verified fixed dimension `((embedding::extensions.halfvec(D)))` combined with `WHERE embedding_dimensions = D` so the planner uses the HNSW index safely whenever queries filter `WHERE kc.embedding_dimensions = extensions.vector_dims(query_embedding)`!
4. **Query Planner Alignment Check with `0003_hybrid_rag_functions.sql`:**
   - Look at `0003_hybrid_rag_functions.sql:43-47`:
     ```sql
     from private.knowledge_chunks kc
     inner join published_docs pd on pd.id = kc.document_id
     where kc.embedding_dimensions = extensions.vector_dims(query_embedding)
     order by kc.embedding <=> query_embedding asc
     ```
   - **Critical Technical Finding (`AI-02` Audit):** For PostgreSQL's planner to match an expression HNSW index `ON private.knowledge_chunks USING hnsw ((embedding::extensions.halfvec(1024)) extensions.halfvec_cosine_ops) WHERE embedding_dimensions = 1024`, the `ORDER BY` expression in `0003_hybrid_rag_functions.sql` (or an updated `0005` replacement function) **MUST ALSO cast both sides identically** (`(kc.embedding::extensions.halfvec(1024)) <=> (query_embedding::extensions.halfvec(1024))` with `WHERE kc.embedding_dimensions = 1024`) — OR once the production provider (`BAAI/bge-m3`, `1,024d`) is locked by `AI-01` + User, `0005_vector_hnsw_index.sql` alters the column type directly to `extensions.halfvec(1024)` so `kc.embedding <=> query_embedding` hits the standard HNSW index with zero expression-mismatch risk!
   - **Architectural Choice:** **Direct Column Type Lock (`ALTER TABLE private.knowledge_chunks ALTER COLUMN embedding TYPE extensions.halfvec(1024)`) inside `0005_vector_hnsw_index.sql`** (once `1024d` is formally approved!) is cleaner, faster, and guarantees PostgreSQL Index Scan without modifying `ORDER BY` syntax!

---

## 2. Draft SQL Migration (`0005_vector_hnsw_index.sql` — DRAFT ONLY, DO NOT WRITE TO `database/migrations/` BEFORE APPROVAL)

Assuming `BAAI/bge-m3` (`1,024` dimensions) is approved by `AI-01` (PM) and the User following benchmark review:

```sql
-- ============================================================================
-- DRAFT Migration: 0005_vector_hnsw_index.sql (DO NOT DEPLOY WITHOUT APPROVAL)
-- Target Provider : BAAI/bge-m3 (ONNX INT8 / Official FP32 compatible, 1024d)
-- Postgres Target : PostgreSQL 17 + pgvector >= 0.7.0 (schema: extensions)
-- ============================================================================

-- 1. Enforce exact 1024-dimension constraint & typed halfvec(1024) column
alter table private.knowledge_chunks
  drop constraint if exists knowledge_chunks_embedding_dims_locked_chk;

alter table private.knowledge_chunks
  add constraint knowledge_chunks_embedding_dims_locked_chk
  check (embedding_dimensions = 1024);

alter table private.knowledge_chunks
  alter column embedding type extensions.halfvec(1024)
  using embedding::extensions.halfvec(1024);

-- 2. Build HNSW Cosine Index (m = 16, ef_construction = 64 balanced for <= 100k chunks)
-- Note: For zero-downtime migration on a populated production table, run CREATE INDEX CONCURRENTLY
-- outside a transaction block, with maintenance_work_mem >= '512MB'.
set local maintenance_work_mem = '512MB';

create index if not exists knowledge_chunks_embedding_hnsw_1024_idx
  on private.knowledge_chunks
  using hnsw (embedding extensions.halfvec_cosine_ops)
  with (m = 16, ef_construction = 64);

-- 3. Update match_knowledge_chunks parameter type to extensions.halfvec(1024) so
--    PostgreSQL planner selects Index Scan on knowledge_chunks_embedding_hnsw_1024_idx.
create or replace function private.match_knowledge_chunks(
  query_text text,
  query_tokens text,
  query_embedding extensions.halfvec(1024),
  match_count int default 6,
  rrf_k int default 60
)
returns table (
  chunk_id bigint,
  document_id bigint,
  document_slug text,
  document_title text,
  heading_path text,
  content text,
  cosine_similarity float8,
  lexical_score float8,
  rrf_score float8
)
language sql
stable
security invoker
set search_path = extensions, pg_catalog
as $$
  with published_docs as (
    select id, slug, title
    from private.knowledge_documents
    where status = 'published'
  ),
  semantic_candidates as (
    select
      kc.id as chunk_id,
      1.0 - (kc.embedding <=> query_embedding) as sim_score,
      row_number() over (order by kc.embedding <=> query_embedding asc) as sem_rank
    from private.knowledge_chunks kc
    inner join published_docs pd on pd.id = kc.document_id
    order by kc.embedding <=> query_embedding asc
    limit greatest(match_count * 4, 20)
  ),
  lexical_candidates as (
    select
      kc.id as chunk_id,
      greatest(
        case
          when coalesce(btrim(query_tokens), '') <> ''
          then ts_rank_cd(kc.fts, plainto_tsquery('simple', query_tokens))::float8
          else 0.0
        end,
        case
          when coalesce(btrim(query_text), '') <> ''
          then extensions.similarity(kc.content, query_text)::float8
          else 0.0
        end
      ) as lex_score,
      row_number() over (
        order by
          greatest(
            case
              when coalesce(btrim(query_tokens), '') <> ''
              then ts_rank_cd(kc.fts, plainto_tsquery('simple', query_tokens))::float8
              else 0.0
            end,
            case
              when coalesce(btrim(query_text), '') <> ''
              then extensions.similarity(kc.content, query_text)::float8
              else 0.0
            end
          ) desc
      ) as lex_rank
    from private.knowledge_chunks kc
    inner join published_docs pd on pd.id = kc.document_id
    where
      (
        coalesce(btrim(query_tokens), '') <> ''
        and kc.fts @@ plainto_tsquery('simple', query_tokens)
      )
      or (
        coalesce(btrim(query_text), '') <> ''
        and extensions.similarity(kc.content, query_text) >= 0.15
      )
    order by lex_score desc
    limit greatest(match_count * 4, 20)
  ),
  fused as (
    select
      coalesce(s.chunk_id, l.chunk_id) as chunk_id,
      coalesce(s.sim_score, 0.0) as cosine_similarity,
      coalesce(l.lex_score, 0.0) as lexical_score,
      coalesce(1.0 / (rrf_k + s.sem_rank), 0.0)
        + coalesce(1.0 / (rrf_k + l.lex_rank), 0.0) as rrf_score
    from semantic_candidates s
    full outer join lexical_candidates l on l.chunk_id = s.chunk_id
  )
  select
    kc.id as chunk_id,
    pd.id as document_id,
    pd.slug as document_slug,
    pd.title as document_title,
    kc.heading_path,
    kc.content,
    f.cosine_similarity,
    f.lexical_score,
    f.rrf_score
  from fused f
  inner join private.knowledge_chunks kc on kc.id = f.chunk_id
  inner join published_docs pd on pd.id = kc.document_id
  order by f.rrf_score desc, f.cosine_similarity desc
  limit match_count;
$$;

revoke drop on function private.match_knowledge_chunks(text, text, extensions.halfvec(1024), int, int) from public;
revoke all on function private.match_knowledge_chunks(text, text, extensions.halfvec(1024), int, int)
  from public, anon, authenticated;
grant execute on function private.match_knowledge_chunks(text, text, extensions.halfvec(1024), int, int)
  to service_role;
```

*(Note: Drop the old unparameterized overload `drop function if exists private.match_knowledge_chunks(text, text, extensions.halfvec, int, int);` inside `0005` so only the typed `halfvec(1024)` signature remains.)*

---

## 3. HNSW Parameter Tuning, Benchmark Alignment & Storage Projection (`1,024` Dimensions)

- **Verified Benchmark Alignment (`[VERIFIED: benchmark_summary.json]`):**
  - Both `bge_m3_onnx_int8` (`Xenova/bge-m3` INT8) and `bge_m3_fp32` (`BAAI/bge-m3` Official FP32) were executed live on `2026-11-26` and confirmed `actual_dimension = 1024` (`L2-normalized float32` output, `pgvector_halfvec_hnsw_compatible = true`).
  - Casting L2-normalized `1,024d` embeddings to `extensions.halfvec(1024)` with `extensions.halfvec_cosine_ops` matches the exact `actual_dimension` and cosine distance (`<=>`) metric verified in `scripts/embedding_benchmark/run_single_provider.py`.
- **`m = 16`, `ef_construction = 64`:** Default high-recall sweet spot for `1k–100k` mental-health knowledge chunks; runtime `SET LOCAL hnsw.ef_search = 80;` can raise ANN recall vs. exact KNN above `0.99` if needed.
- **Projected Size (`[CALCULATED THEORETICAL]` — Pending Live DB Measurement):**
  - Raw `halfvec(1024)` tuple payload: `2,056 bytes` (`~2.01 KB/chunk`, `19.61 MB` per `10,000` chunks, `196.08 MB` per `100,000` chunks)
  - HNSW graph links (`m = 16`, ~`2 * m * 8` bytes + page/header overhead): `~0.5–0.9 KB/chunk` + vector copy in index pages (`~2.1 KB/chunk`) → total index size `~28–35 MB` per `10,000` chunks.

---

## 4. Mandatory Live Database Verification Protocol (Pending Provisioned Isolated DB)

Once an isolated PostgreSQL 17 + `pgvector` test instance is provisioned (`Path A` on Drive `E:` or `Path B` isolated test project) AND `AI-01` + User approve `0005`:
1. Seed `>= 1,000` synthetic `halfvec(1024)` rows (disable sequential scan fallback via `SET LOCAL enable_seqscan = off;` during small-table plan verification).
2. Run `EXPLAIN (ANALYZE, BUFFERS)` on `private.match_knowledge_chunks(...)` and verify `Index Scan using knowledge_chunks_embedding_hnsw_1024_idx` appears in the query plan.
3. Measure exact vs. HNSW ANN `Recall@10` across `hnsw.ef_search IN (40, 80, 120)` (require ANN-vs-Exact `Recall@10 >= 0.98`).
4. Capture real `pg_relation_size('private.knowledge_chunks')` and `pg_relation_size('private.knowledge_chunks_embedding_hnsw_1024_idx')`.

| Live DB HNSW Check | Current Status | Evidence / Reason |
| :--- | :---: | :--- |
| `EXPLAIN (ANALYZE, BUFFERS)` Index Scan proof | **`VERIFIED (ISOLATED PG 17.4 TEST DB)`** | Verified `Index Scan using knowledge_chunks_embedding_hnsw_1024_idx` (`0.749 ms`, `378` buffers vs `75.633 ms` Seq Scan on `10,000` synthetic rows) — see [HNSW_RUNTIME_TEST_RESULTS.md](file:///e:/PUIJAI-AI/docs/HNSW_RUNTIME_TEST_RESULTS.md) |
| ANN vs. Exact KNN `Recall@10` on Postgres | **`VERIFIED (ISOLATED PG 17.4 TEST DB)`** | Measured `Recall@5 = 0.9867`, `Recall@10 = 0.9833`, `P95 = 0.405–0.665 ms` (`ef_search = 40/80/120`) on `PostgreSQL 17.4` + `pgvector 0.8.7` |
| Measured `pg_relation_size` of HNSW index | **`VERIFIED (ISOLATED PG 17.4 TEST DB)`** | `27,320,320 bytes` (`26.05 MiB` / `26 MB`) for `10,000` `halfvec(1024)` rows (`total_relation_size = 71.23 MiB`) |
| Production `0005_vector_hnsw_index.sql` & Full Supabase `pgTAP` | **`UNVERIFIED (LOCKED)`** | `0005` intentionally **NOT CREATED** pending `AI-01` & User Production Approval; full Supabase `pgTAP` RLS awaits Docker/Supabase test stack |

