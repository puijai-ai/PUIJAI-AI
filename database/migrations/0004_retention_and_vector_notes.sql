-- ============================================================================
-- Migration: 0004_retention_and_vector_notes.sql
-- Purpose  : (1) PDPA Section 24 operational data retention purge function &
--                safe two-phase Storage cleanup lifecycle (C-1 fix: preserves
--                storage_path until Worker confirms deletion, with retry &
--                permanent-failure audit handling).
--            (2) Explicit governance gate for HNSW vector index creation once
--                Embedding Provider & Vector Dimension are verified with proof.
-- ============================================================================

create or replace function private.purge_expired_operational_data()
returns table (
  deleted_webhook_events bigint,
  deleted_idempotency_keys bigint,
  expired_data_exports bigint
)
language plpgsql
security invoker
set search_path = 'pg_catalog'
as $$
declare
  v_webhooks bigint := 0;
  v_idem bigint := 0;
  v_exports bigint := 0;
begin
  -- Purge raw LINE webhook payloads older than 14 days
  delete from private.webhook_events
  where received_at < now() - interval '14 days';
  get diagnostics v_webhooks = row_count;

  -- Purge idempotency cache older than 48 hours
  delete from private.idempotency_keys
  where created_at < now() - interval '48 hours';
  get diagnostics v_idem = row_count;

  -- Phase 1 of PDPA export cleanup:
  -- Mark expired exports and queue Storage cleanup while PRESERVING storage_path
  -- so the Worker can deterministically delete the file from `user-exports`.
  update private.data_exports
  set status = 'expired',
      storage_cleanup_status = case
        when storage_path is not null then 'pending'
        else 'not_applicable'
      end
  where status = 'ready'
    and expires_at is not null
    and expires_at < now();
  get diagnostics v_exports = row_count;

  return query select v_webhooks, v_idem, v_exports;
end;
$$;

-- Phase 2A: Called by Worker ONLY AFTER Supabase Storage confirms object deletion (200/404)
create or replace function private.mark_data_export_storage_deleted(
  p_export_job_id uuid
)
returns boolean
language plpgsql
security invoker
set search_path = 'pg_catalog'
as $$
declare
  v_updated int := 0;
begin
  update private.data_exports
  set storage_path = null,
      storage_cleanup_status = 'deleted',
      cleanup_last_error = null,
      cleaned_up_at = now()
  where export_job_id = p_export_job_id
    and status = 'expired'
    and storage_cleanup_status in ('pending', 'failed');

  get diagnostics v_updated = row_count;
  return v_updated = 1;
end;
$$;

-- Phase 2B: Called by Worker when Storage deletion fails; retains storage_path for retry
-- and escalates to `failed` + private.audit_logs after max retries (5).
create or replace function private.record_data_export_cleanup_failure(
  p_export_job_id uuid,
  p_error_detail text,
  p_max_retries int default 5
)
returns text
language plpgsql
security invoker
set search_path = 'pg_catalog'
as $$
declare
  v_user_id uuid;
  v_next_retries int;
  v_next_status text;
begin
  update private.data_exports
  set cleanup_retry_count = cleanup_retry_count + 1,
      cleanup_last_error = left(coalesce(p_error_detail, 'unknown_storage_delete_error'), 1000),
      storage_cleanup_status = case
        when cleanup_retry_count + 1 >= greatest(p_max_retries, 1) then 'failed'
        else 'pending'
      end
  where export_job_id = p_export_job_id
    and status = 'expired'
    and storage_path is not null
    and storage_cleanup_status in ('pending', 'failed')
  returning user_id, cleanup_retry_count, storage_cleanup_status
  into v_user_id, v_next_retries, v_next_status;

  if v_next_status = 'failed' then
    insert into private.audit_logs (
      actor_id,
      subject_user_id,
      action,
      resource_type,
      resource_id,
      metadata
    )
    values (
      null,
      v_user_id,
      'pdpa_export_storage_cleanup_failed',
      'data_export',
      p_export_job_id::text,
      jsonb_build_object(
        'retry_count', v_next_retries,
        'error', left(coalesce(p_error_detail, 'unknown_storage_delete_error'), 1000)
      )
    );
  end if;

  return coalesce(v_next_status, 'not_found');
end;
$$;

revoke all on function private.purge_expired_operational_data()
  from public, anon, authenticated;
grant execute on function private.purge_expired_operational_data()
  to service_role;

revoke all on function private.mark_data_export_storage_deleted(uuid)
  from public, anon, authenticated;
grant execute on function private.mark_data_export_storage_deleted(uuid)
  to service_role;

revoke all on function private.record_data_export_cleanup_failure(uuid, text, int)
  from public, anon, authenticated;
grant execute on function private.record_data_export_cleanup_failure(uuid, text, int)
  to service_role;

-- Schedule daily retention cleanup at 02:15 UTC (09:15 ICT) if pg_cron is enabled
do $$
begin
  if exists (select 1 from pg_extension where extname = 'pg_cron') then
    if not exists (
      select 1 from cron.job where jobname = 'puijai_daily_pdpa_retention_purge'
    ) then
      perform cron.schedule(
        'puijai_daily_pdpa_retention_purge',
        '15 2 * * *',
        'select private.purge_expired_operational_data();'
      );
    end if;
  end if;
end
$$;

-- ============================================================================
-- GATED FOLLOW-UP MIGRATION (0005_vector_hnsw_index.sql — DO NOT ASSUME DIM)
-- ============================================================================
-- Once Embedding Provider, Model ID, and verified output dimension <D> are
-- confirmed with documentation/API evidence, author 0005_vector_hnsw_index.sql:
--
--   create index knowledge_chunks_embedding_hnsw_idx
--     on private.knowledge_chunks
--     using hnsw ((embedding::extensions.halfvec(<D>)) extensions.halfvec_cosine_ops)
--     where embedding_dimensions = <D>;
-- ============================================================================
