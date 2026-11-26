-- ============================================================================
-- Migration: 0001_init_core.sql
-- Purpose  : Core extensions, private/public schemas, PUIJAI mental-health
--            risk-detection tables, pgmq queues, Thai pre-tokenized FTS +
--            pg_trgm + dimension-safe pgvector storage, and FK indexes.
-- Note     : Vector dimension & HNSW index are intentionally NOT assumed here.
--            See 0004_retention_and_vector_notes.sql for the gated HNSW step.
-- ============================================================================

create schema if not exists extensions;
create schema if not exists private;

create extension if not exists vector with schema extensions;
create extension if not exists pg_trgm with schema extensions;
create extension if not exists pgmq;

-- Isolate private schema from Supabase Data API roles
revoke all on schema private from public, anon, authenticated;
grant usage on schema private to service_role;

-- Initialize durable webhook event queues (idempotent)
do $$
begin
  if not exists (
    select 1 from pgmq.list_queues() where queue_name = 'line_inbound_events'
  ) then
    perform pgmq.create('line_inbound_events');
  end if;

  if not exists (
    select 1 from pgmq.list_queues() where queue_name = 'line_inbound_dlq'
  ) then
    perform pgmq.create('line_inbound_dlq');
  end if;
end
$$;

-- ============================================================================
-- 1. PUBLIC SCHEMA (Read-scoped under RLS; sensitive writes via Backend API)
-- ============================================================================

create table public.consent_versions (
  version_code text primary key,
  title_th text not null,
  body_markdown_th text not null,
  requires_sensitive_pdpa boolean not null default true,
  is_active boolean not null default true,
  effective_from timestamptz not null default now(),
  created_at timestamptz not null default now()
);

create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  line_user_id text not null unique check (line_user_id ~ '^U[0-9a-f]{32}$'),
  display_name text not null default '',
  avatar_url text,
  locale text not null default 'th-TH',
  active_consent_version text references public.consent_versions(version_code),
  onboarding_completed_at timestamptz,
  last_seen_at timestamptz not null default now(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index profiles_active_consent_version_idx
  on public.profiles (active_consent_version);

create table public.user_consents (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.profiles(id) on delete cascade,
  version_code text not null references public.consent_versions(version_code),
  purpose_code text not null check (
    purpose_code in ('core_service', 'sensitive_ai_processing', 'research_analytics')
  ),
  is_granted boolean not null,
  source_channel text not null check (source_channel in ('liff', 'mobile_web', 'line_postback')),
  ip_hash text,
  user_agent text,
  actioned_at timestamptz not null default now()
);

create index user_consents_user_id_version_idx
  on public.user_consents (user_id, version_code, actioned_at desc);
create index user_consents_version_code_idx
  on public.user_consents (version_code);

create table public.conversations (
  id bigint generated always as identity primary key,
  public_id uuid not null unique default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  status text not null default 'active' check (
    status in ('active', 'archived', 'escalated')
  ),
  summary_memory text not null default '',
  turn_count int not null default 0 check (turn_count >= 0),
  last_message_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);

create index conversations_user_id_last_msg_idx
  on public.conversations (user_id, last_message_at desc);

create table public.messages (
  id bigint generated always as identity primary key,
  conversation_id bigint not null references public.conversations(id) on delete cascade,
  user_id uuid not null references public.profiles(id) on delete cascade,
  role text not null check (role in ('user', 'assistant', 'system')),
  content_type text not null check (
    content_type in ('text', 'flex', 'image', 'audio', 'file', 'postback')
  ),
  content_text text,
  flex_payload jsonb,
  media_storage_path text,
  line_message_id text unique,
  created_at timestamptz not null default now()
);

create index messages_conversation_id_id_desc_idx
  on public.messages (conversation_id, id desc);
create index messages_user_id_created_at_idx
  on public.messages (user_id, created_at desc);

-- Confirmed PUIJAI Mental-Health Domain: Structured self-check-ins via LIFF / Mobile Web
create table public.wellness_checkins (
  id bigint generated always as identity primary key,
  public_id uuid not null unique default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  conversation_id bigint references public.conversations(id) on delete set null,
  mood_score smallint not null check (mood_score between 1 and 5),
  stress_score smallint not null check (stress_score between 1 and 5),
  sleep_quality smallint not null check (sleep_quality between 1 and 5),
  note_text text check (note_text is null or char_length(note_text) <= 2000),
  recorded_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);

create index wellness_checkins_user_recorded_idx
  on public.wellness_checkins (user_id, recorded_at desc);
create index wellness_checkins_conversation_id_idx
  on public.wellness_checkins (conversation_id);

-- Confirmed PUIJAI Mental-Health Domain: Context-aware risk screening assessments (Backend write-only)
create table public.risk_assessments (
  id bigint generated always as identity primary key,
  public_id uuid not null unique default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  conversation_id bigint references public.conversations(id) on delete set null,
  source_message_id bigint references public.messages(id) on delete set null,
  source_checkin_id bigint references public.wellness_checkins(id) on delete set null,
  risk_level text not null check (
    risk_level in ('none', 'low', 'moderate', 'high', 'critical')
  ),
  risk_categories text[] not null default '{}',
  escalation_action text not null check (
    escalation_action in ('none', 'self_care_guide', 'check_in_prompt', 'hotline_1323', 'emergency_1669', 'human_handoff')
  ),
  confidence numeric(4, 3) not null check (confidence >= 0.0 and confidence <= 1.0),
  rationale_th text,
  assessed_at timestamptz not null default now()
);

create index risk_assessments_user_assessed_idx
  on public.risk_assessments (user_id, assessed_at desc);
create index risk_assessments_conversation_id_idx
  on public.risk_assessments (conversation_id);
create index risk_assessments_source_message_id_idx
  on public.risk_assessments (source_message_id);
create index risk_assessments_source_checkin_id_idx
  on public.risk_assessments (source_checkin_id);

-- ============================================================================
-- 2. PRIVATE SCHEMA (Backend & AI Engine Server Roles Only)
-- ============================================================================

create table private.webhook_events (
  webhook_event_id text primary key,
  line_user_id text,
  event_type text not null,
  is_redelivery boolean not null default false,
  status text not null default 'queued' check (
    status in ('queued', 'processing', 'processed', 'failed', 'ignored')
  ),
  retry_count int not null default 0 check (retry_count >= 0),
  error_detail text,
  raw_payload jsonb not null,
  received_at timestamptz not null default now(),
  processed_at timestamptz
);

create index webhook_events_status_received_idx
  on private.webhook_events (status, received_at);

-- Composite PK prevents cross-user or cross-endpoint idempotency key collisions
create table private.idempotency_keys (
  user_id uuid not null references public.profiles(id) on delete cascade,
  endpoint text not null,
  key_uuid uuid not null,
  response_status int not null,
  response_body jsonb not null,
  created_at timestamptz not null default now(),
  primary key (user_id, endpoint, key_uuid)
);

create index idempotency_keys_created_at_idx
  on private.idempotency_keys (created_at);

-- Tracks PDPA Right to Data Portability jobs (POST /api/v1/me/data-export & GET status)
-- storage_path is preserved after expiration until the Worker confirms object deletion
create table private.data_exports (
  export_job_id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  status text not null default 'preparing' check (
    status in ('preparing', 'ready', 'failed', 'expired')
  ),
  storage_path text,
  storage_cleanup_status text not null default 'not_applicable' check (
    storage_cleanup_status in ('not_applicable', 'pending', 'deleted', 'failed')
  ),
  cleanup_retry_count int not null default 0 check (cleanup_retry_count >= 0),
  cleanup_last_error text,
  cleaned_up_at timestamptz,
  expires_at timestamptz,
  created_at timestamptz not null default now()
);

create index data_exports_user_id_created_idx
  on private.data_exports (user_id, created_at desc);
create index data_exports_pending_cleanup_idx
  on private.data_exports (storage_cleanup_status, expires_at)
  where storage_cleanup_status in ('pending', 'failed');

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

-- Thai-safe Hybrid RAG chunks:
-- 1) search_tokens holds space-delimited Thai words produced at ingest (pythainlp/ICU)
-- 2) content has a pg_trgm GIN index as fuzzy/unsegmented Thai substring fallback
-- 3) embedding uses unparameterized halfvec with verified embedding_dimensions metadata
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

create table private.ai_runs (
  id bigint generated always as identity primary key,
  trace_id uuid not null unique,
  user_id uuid not null references public.profiles(id) on delete cascade,
  request_message_id bigint references public.messages(id) on delete set null,
  response_message_id bigint references public.messages(id) on delete set null,
  pipeline_stage text not null,
  model_name text not null,
  prompt_version text not null,
  input_tokens int not null default 0 check (input_tokens >= 0),
  output_tokens int not null default 0 check (output_tokens >= 0),
  latency_ms int not null check (latency_ms >= 0),
  safety_verdict text not null check (
    safety_verdict in ('pass', 'crisis_escalated', 'prompt_injection_blocked', 'post_guard_rewritten')
  ),
  citations jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create index ai_runs_user_id_created_idx
  on private.ai_runs (user_id, created_at desc);
create index ai_runs_request_message_id_idx
  on private.ai_runs (request_message_id);
create index ai_runs_response_message_id_idx
  on private.ai_runs (response_message_id);

create table private.audit_logs (
  id bigint generated always as identity primary key,
  actor_id uuid,
  subject_user_id uuid,
  action text not null,
  resource_type text not null,
  resource_id text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index audit_logs_subject_user_created_idx
  on private.audit_logs (subject_user_id, created_at desc);

-- Maintain updated_at on public.profiles automatically
create or replace function private.touch_updated_at()
returns trigger
language plpgsql
security invoker
set search_path = ''
as $$
begin
  new.updated_at := pg_catalog.now();
  return new;
end;
$$;

revoke execute on function private.touch_updated_at() from public, anon, authenticated;

create trigger profiles_touch_updated_at
  before update on public.profiles
  for each row
  execute function private.touch_updated_at();
