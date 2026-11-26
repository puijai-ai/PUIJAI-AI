-- ============================================================================
-- Migration: 0002_rls_and_storage.sql
-- Purpose  : Row-Level Security (RLS) across 100% of public & private tables
--            plus private Supabase Storage buckets (user-media, user-exports).
-- Policy   : All structured writes (consents, check-ins, messages, risk scores,
--            exports, erasure) are mediated via Backend API (service_role) so
--            Pydantic validation, PDPA checks, and Idempotency cannot be bypassed.
-- ============================================================================

-- Enable RLS on 100% of public tables
alter table public.consent_versions enable row level security;
alter table public.profiles enable row level security;
alter table public.user_consents enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.wellness_checkins enable row level security;
alter table public.risk_assessments enable row level security;

-- Enable RLS on 100% of private tables (defense in depth)
alter table private.webhook_events enable row level security;
alter table private.idempotency_keys enable row level security;
alter table private.data_exports enable row level security;
alter table private.knowledge_documents enable row level security;
alter table private.knowledge_chunks enable row level security;
alter table private.ai_runs enable row level security;
alter table private.audit_logs enable row level security;

-- Lock down private schema tables strictly to server roles
revoke all on all tables in schema private from public, anon, authenticated;
grant all on all tables in schema private to service_role;
grant usage, select on all sequences in schema private to service_role;

-- Explicit least-privilege grants on public schema
revoke all on all tables in schema public from public, anon, authenticated;
grant select on public.consent_versions to anon, authenticated;
grant select, update (display_name, avatar_url, locale, onboarding_completed_at) on public.profiles to authenticated;
grant select on public.user_consents to authenticated;
grant select on public.conversations to authenticated;
grant select on public.messages to authenticated;
grant select on public.wellness_checkins to authenticated;
grant select on public.risk_assessments to authenticated;

-- 1. consent_versions: Active PDPA notices readable before login/consent
create policy "consent_versions_select_active"
  on public.consent_versions
  for select
  to anon, authenticated
  using (is_active = true);

-- 2. profiles: Read & update own non-sensitive profile columns only
create policy "profiles_select_own"
  on public.profiles
  for select
  to authenticated
  using ((select auth.uid()) = id);

create policy "profiles_update_own"
  on public.profiles
  for update
  to authenticated
  using ((select auth.uid()) = id)
  with check ((select auth.uid()) = id);

-- 3. user_consents: Read own immutable PDPA consent ledger
create policy "user_consents_select_own"
  on public.user_consents
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

-- 4. conversations: Strict row ownership
create policy "conversations_select_own"
  on public.conversations
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

-- 5. messages: Strict row ownership
create policy "messages_select_own"
  on public.messages
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

-- 6. wellness_checkins: Read own check-ins (writes strictly mediated by Backend API)
create policy "wellness_checkins_select_own"
  on public.wellness_checkins
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

-- 7. risk_assessments: Read own risk screening records (tamper-proof; Backend write-only)
create policy "risk_assessments_select_own"
  on public.risk_assessments
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

-- 8. Private Supabase Storage Buckets: user-media & user-exports
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
  (
    'user-media',
    'user-media',
    false,
    10485760,
    array['image/jpeg', 'image/png', 'image/webp', 'audio/mp4', 'audio/mpeg', 'audio/x-m4a']
  ),
  (
    'user-exports',
    'user-exports',
    false,
    26214400,
    array['application/json', 'application/zip']
  )
on conflict (id) do update
set
  public = excluded.public,
  file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;

create policy "user_media_select_own"
  on storage.objects
  for select
  to authenticated
  using (
    bucket_id = 'user-media'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

create policy "user_media_insert_own"
  on storage.objects
  for insert
  to authenticated
  with check (
    bucket_id = 'user-media'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

create policy "user_media_update_own"
  on storage.objects
  for update
  to authenticated
  using (
    bucket_id = 'user-media'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  )
  with check (
    bucket_id = 'user-media'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

create policy "user_exports_select_own"
  on storage.objects
  for select
  to authenticated
  using (
    bucket_id = 'user-exports'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );
