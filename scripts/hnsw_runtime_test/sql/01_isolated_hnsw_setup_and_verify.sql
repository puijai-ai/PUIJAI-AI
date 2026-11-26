-- ============================================================================
-- PUIJAI — Isolated PostgreSQL 17 + pgvector halfvec(1024) HNSW Runtime Test
-- Owner      : AI-02 Gemini 4 Carbon
-- Target     : ISOLATED EPHEMERAL TEST DATABASE ONLY (NEVER RUN ON PRODUCTION!)
-- Provenance : 100% synthetic deterministic vectors & synthetic Thai tokens (0 PII)
-- ============================================================================

\pset pager off
\timing on

-- ----------------------------------------------------------------------------
-- STEP 4: Verify PostgreSQL 17+ & CREATE EXTENSION vector / pg_trgm
-- ----------------------------------------------------------------------------
select current_database() as isolated_db_name, version() as postgres_version;

do $$
declare
  v_major int;
begin
  if current_database() ilike '%prod%' then
    raise exception 'PRODUCTION SAFETY ABORT: Refusing to execute test suite on database %', current_database();
  end if;
  v_major := current_setting('server_version_num')::int / 10000;
  if v_major < 17 then
    raise warning 'Target spec expects PostgreSQL 17+, detected major version %', v_major;
  end if;
end $$;

create schema if not exists extensions;
create schema if not exists private;

create extension if not exists vector with schema extensions;
create extension if not exists pg_trgm with schema extensions;

set search_path = public, extensions;

select extname, extversion, n.nspname as schema_name
from pg_extension e
inner join pg_namespace n on n.oid = e.extnamespace
where extname in ('vector', 'pg_trgm')
order by extname;

-- ----------------------------------------------------------------------------
-- STEP 5: Apply Baseline Tables (0001/0003) + Candidate halfvec(1024) HNSW Migration
--         (Isolated test schema only — 0005 is NOT created in database/migrations/)
-- ----------------------------------------------------------------------------
drop table if exists private.knowledge_chunks cascade;
drop table if exists private.knowledge_documents cascade;

create table private.knowledge_documents (
  id bigint generated always as identity primary key,
  slug text not null unique,
  title text not null,
  category text not null,
  source_url text,
  checksum_sha256 text not null,
  status text not null default 'draft' check (
    status in ('draft', 'published', 'retired')
  ),
  published_at timestamptz,
  updated_at timestamptz not null default now()
);

create table private.knowledge_chunks (
  id bigint generated always as identity primary key,
  document_id bigint not null references private.knowledge_documents(id) on delete cascade,
  chunk_index int not null check (chunk_index >= 0),
  heading_path text,
  content text not null,
  search_tokens text not null,
  token_count int not null check (token_count > 0),
  embedding_provider text not null,
  embedding_model text not null,
  embedding_dimensions int not null check (embedding_dimensions > 0),
  embedding extensions.halfvec not null check (
    extensions.vector_dims(embedding) = embedding_dimensions
  ),
  fts tsvector generated always as (
    to_tsvector('simple', search_tokens)
  ) stored,
  metadata jsonb not null default '{}'::jsonb,
  unique (document_id, chunk_index)
);

create index knowledge_chunks_document_id_idx
  on private.knowledge_chunks (document_id);
create index knowledge_chunks_fts_gin_idx
  on private.knowledge_chunks using gin (fts);
create index knowledge_chunks_content_trgm_idx
  on private.knowledge_chunks using gin (content extensions.gin_trgm_ops);
create index knowledge_chunks_embedding_dims_idx
  on private.knowledge_chunks (embedding_dimensions);

-- Candidate Migration under test: lock halfvec(1024) + HNSW cosine index
alter table private.knowledge_chunks
  add constraint knowledge_chunks_embedding_dims_locked_chk
  check (embedding_dimensions = 1024);

alter table private.knowledge_chunks
  alter column embedding type extensions.halfvec(1024)
  using embedding::extensions.halfvec(1024);

set maintenance_work_mem = '512MB';

create index knowledge_chunks_embedding_hnsw_1024_idx
  on private.knowledge_chunks
  using hnsw (embedding extensions.halfvec_cosine_ops)
  with (m = 16, ef_construction = 64);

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

-- ----------------------------------------------------------------------------
-- STEP 6: Seed 10,000 Deterministic Synthetic Records (Zero PII, Zero Real Data)
-- ----------------------------------------------------------------------------
select setseed(0.20261126);

insert into private.knowledge_documents (slug, title, category, checksum_sha256, status, published_at)
select
  format('syn-doc-%s', lpad(g::text, 2, '0')),
  format('เอกสารความรู้สังเคราะห์ชุดที่ %s', g),
  format('synthetic_topic_%s', g),
  md5('synthetic-doc-' || g::text) || md5('checksum-' || g::text),
  'published',
  now()
from generate_series(1, 20) as g;

-- Helper generating deterministic L2-normalized 1024d clustered unit vectors
create or replace function pg_temp.make_synthetic_halfvec_1024(cluster_id int, jitter_seed int)
returns extensions.halfvec(1024)
language sql
volatile
as $$
  with raw as materialized (
    select
      d,
      (
        case when ((d - 1) % 20) + 1 = cluster_id then 1.25 else 0.0 end
        + (sin((jitter_seed * 131 + d * 17)::float8) * 0.35)
        + ((random() - 0.5) * 0.20)
      ) as val
    from generate_series(1, 1024) as d
  ),
  normed as (
    select sqrt(sum(val * val)) as l2 from raw
  )
  select (
    '[' || string_agg(round((raw.val / greatest(normed.l2, 1e-9))::numeric, 6)::text, ',' order by raw.d) || ']'
  )::extensions.halfvec(1024)
  from raw cross join normed;
$$;

insert into private.knowledge_chunks (
  document_id,
  chunk_index,
  heading_path,
  content,
  search_tokens,
  token_count,
  embedding_provider,
  embedding_model,
  embedding_dimensions,
  embedding,
  metadata
)
select
  ((i - 1) % 20) + 1 as document_id,
  (i - 1) / 20 as chunk_index,
  format('หัวข้อสังเคราะห์ %s > ย่อย %s', ((i - 1) % 20) + 1, i),
  format(
    'เนื้อหาสังเคราะห์เพื่อการทดสอบดัชนีเวกเตอร์ลำดับที่ %s แนวทางดูแลใจเบื้องต้น การพักผ่อน และสายด่วนสุขภาพจิต 1323 โดยไม่มีข้อมูลส่วนบุคคล',
    i
  ),
  format('เนื้อหา สังเคราะห์ ทดสอบ ดัชนี เวกเตอร์ ดูแลใจ พักผ่อน สายด่วน 1323 ลำดับ %s', i),
  14,
  'self_hosted_onnx_int8',
  'BAAI/bge-m3',
  1024,
  pg_temp.make_synthetic_halfvec_1024(((i - 1) % 20) + 1, i),
  jsonb_build_object('synthetic', true, 'provenance', 'hnsw_runtime_test_10k_no_pii')
from generate_series(1, 10000) as i;

vacuum analyze private.knowledge_documents;
vacuum analyze private.knowledge_chunks;

-- ----------------------------------------------------------------------------
-- STEP 8: Verify Row Count & Physical Table / HNSW Index Storage Sizes
-- ----------------------------------------------------------------------------
select
  count(*) as verified_chunk_count,
  min(extensions.vector_dims(embedding)) as min_dim,
  max(extensions.vector_dims(embedding)) as max_dim,
  pg_relation_size('private.knowledge_chunks') as table_heap_bytes,
  pg_size_pretty(pg_relation_size('private.knowledge_chunks')) as table_heap_pretty,
  pg_relation_size('private.knowledge_chunks_embedding_hnsw_1024_idx') as hnsw_index_bytes,
  pg_size_pretty(pg_relation_size('private.knowledge_chunks_embedding_hnsw_1024_idx')) as hnsw_index_pretty,
  pg_total_relation_size('private.knowledge_chunks') as total_relation_bytes,
  pg_size_pretty(pg_total_relation_size('private.knowledge_chunks')) as total_relation_pretty
from private.knowledge_chunks;

-- ----------------------------------------------------------------------------
-- STEP 9: EXPLAIN (ANALYZE, BUFFERS) Proof — Exact Seq Scan vs. HNSW Index Scan
-- ----------------------------------------------------------------------------
create temp table tmp_query_vectors as
select
  q as query_id,
  pg_temp.make_synthetic_halfvec_1024(((q - 1) % 20) + 1, 90000 + q) as qvec
from generate_series(1, 30) as q;

-- 9A: Natural Planner Check (enable_seqscan = on) on 10,000 rows
set hnsw.ef_search = 80;
explain (analyze, buffers)
select id, 1.0 - (embedding <=> (select qvec from tmp_query_vectors where query_id = 1)) as cosine_sim
from private.knowledge_chunks
order by embedding <=> (select qvec from tmp_query_vectors where query_id = 1) asc
limit 10;

-- 9B: Hybrid RAG Function EXPLAIN (ANALYZE, BUFFERS)
explain (analyze, buffers)
select chunk_id, document_slug, cosine_similarity, lexical_score, rrf_score
from private.match_knowledge_chunks(
  'แนวทางดูแลใจเบื้องต้น สายด่วน 1323',
  'ดูแลใจ สายด่วน 1323',
  (select qvec from tmp_query_vectors where query_id = 1),
  6,
  60
);

-- 9C: Exact KNN Baseline EXPLAIN (ANALYZE, BUFFERS) with Index Scan disabled
begin;
set local enable_indexscan = off;
set local enable_bitmapscan = off;
explain (analyze, buffers)
select id, 1.0 - (embedding <=> (select qvec from tmp_query_vectors where query_id = 1)) as cosine_sim
from private.knowledge_chunks
order by embedding <=> (select qvec from tmp_query_vectors where query_id = 1) asc
limit 10;
commit;

-- ----------------------------------------------------------------------------
-- STEP 7 & 10: Exact Search vs. HNSW ANN Recall@5, Recall@10 & Latency P50/P95
-- ----------------------------------------------------------------------------
create temp table tmp_bench_results (
  mode text not null,
  ef_search int not null,
  query_id int not null,
  elapsed_ms float8 not null,
  top5_ids bigint[] not null,
  top10_ids bigint[] not null
);

do $$
declare
  rec record;
  ef int;
  t0 timestamptz;
  t1 timestamptz;
  ids bigint[];
begin
  -- 1) Exact Search Ground Truth across 30 queries
  perform set_config('enable_indexscan', 'off', true);
  perform set_config('enable_bitmapscan', 'off', true);
  for rec in select query_id, qvec from tmp_query_vectors order by query_id loop
    t0 := clock_timestamp();
    select array_agg(sub.id order by sub.dist asc)
      into ids
      from (
        select kc.id, (kc.embedding <=> rec.qvec) as dist
        from private.knowledge_chunks kc
        order by kc.embedding <=> rec.qvec asc
        limit 10
      ) sub;
    t1 := clock_timestamp();
    insert into tmp_bench_results (mode, ef_search, query_id, elapsed_ms, top5_ids, top10_ids)
    values ('exact_seqscan', 0, rec.query_id, extract(epoch from (t1 - t0)) * 1000.0, ids[1:5], ids[1:10]);
  end loop;

  -- 2) HNSW Approximate Search across ef_search in (40, 80, 120)
  perform set_config('enable_indexscan', 'on', true);
  perform set_config('enable_bitmapscan', 'on', true);
  perform set_config('enable_seqscan', 'off', true);
  foreach ef in array array[40, 80, 120] loop
    perform set_config('hnsw.ef_search', ef::text, true);
    for rec in select query_id, qvec from tmp_query_vectors order by query_id loop
      t0 := clock_timestamp();
      select array_agg(sub.id order by sub.dist asc)
        into ids
        from (
          select kc.id, (kc.embedding <=> rec.qvec) as dist
          from private.knowledge_chunks kc
          order by kc.embedding <=> rec.qvec asc
          limit 10
        ) sub;
      t1 := clock_timestamp();
      insert into tmp_bench_results (mode, ef_search, query_id, elapsed_ms, top5_ids, top10_ids)
      values ('hnsw_ann', ef, rec.query_id, extract(epoch from (t1 - t0)) * 1000.0, ids[1:5], ids[1:10]);
    end loop;
  end loop;
end $$;

with exact_gt as (
  select query_id, top5_ids as gt5, top10_ids as gt10
  from tmp_bench_results
  where mode = 'exact_seqscan'
),
per_query_recall as (
  select
    b.mode,
    b.ef_search,
    b.query_id,
    b.elapsed_ms,
    (
      select count(*)::float8 / 5.0
      from unnest(b.top5_ids) as h(id)
      where h.id = any(g.gt5)
    ) as recall_at_5,
    (
      select count(*)::float8 / 10.0
      from unnest(b.top10_ids) as h(id)
      where h.id = any(g.gt10)
    ) as recall_at_10
  from tmp_bench_results b
  inner join exact_gt g on g.query_id = b.query_id
)
select
  mode,
  ef_search,
  count(*) as queries_evaluated,
  round(avg(recall_at_5)::numeric, 4) as mean_recall_at_5,
  round(avg(recall_at_10)::numeric, 4) as mean_recall_at_10,
  round((percentile_cont(0.50) within group (order by elapsed_ms))::numeric, 3) as latency_p50_ms,
  round((percentile_cont(0.95) within group (order by elapsed_ms))::numeric, 3) as latency_p95_ms,
  round(avg(elapsed_ms)::numeric, 3) as latency_mean_ms
from per_query_recall
group by mode, ef_search
order by ef_search asc;

