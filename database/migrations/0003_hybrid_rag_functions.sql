-- ============================================================================
-- Migration: 0003_hybrid_rag_functions.sql
-- Purpose  : Thai-safe Hybrid RAG retrieval combining:
--            (1) Dimension-safe pgvector halfvec cosine similarity
--            (2) Pre-tokenized Thai Full-Text Search (search_tokens -> fts)
--            (3) pg_trgm trigram substring fallback for unsegmented Thai text
--            Fused via Reciprocal Rank Fusion (RRF, k=60).
-- Security : Placed in `private` schema, SECURITY INVOKER, locked to service_role.
-- ============================================================================

create or replace function private.match_knowledge_chunks(
  query_text text,
  query_tokens text,
  query_embedding extensions.halfvec,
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
set search_path = 'extensions, pg_catalog'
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
    where kc.embedding_dimensions = extensions.vector_dims(query_embedding)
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

revoke all on function private.match_knowledge_chunks(text, text, extensions.halfvec, int, int)
  from public, anon, authenticated;
grant execute on function private.match_knowledge_chunks(text, text, extensions.halfvec, int, int)
  to service_role;
