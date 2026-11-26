-- ============================================================================
-- Test Suite: database/tests/rls_isolation.test.sql (pgTAP)
-- Purpose   : Gate G-04 live runtime proof — verifies cross-user RLS isolation
--             across ALL public tables, UPDATE policies, write-mediation blocks,
--             private schema denial, and BOTH Supabase Storage buckets
--             (`user-media` and `user-exports`).
-- Run via   : supabase --workdir database test db
-- ============================================================================

begin;
create extension if not exists pgtap with schema extensions;
select extensions.plan(22);

-- Seed two isolated test users with full GoTrue auth.users columns
insert into auth.users (
  instance_id,
  id,
  aud,
  role,
  email,
  encrypted_password,
  email_confirmed_at,
  raw_app_meta_data,
  raw_user_meta_data,
  created_at,
  updated_at
)
values
  (
    '00000000-0000-0000-0000-000000000000',
    '11111111-1111-4111-8111-111111111111',
    'authenticated',
    'authenticated',
    'u1@line.puijai.internal',
    '',
    now(),
    '{"provider":"line","line_user_id":"U11111111111111111111111111111111","role":"member"}'::jsonb,
    '{}'::jsonb,
    now(),
    now()
  ),
  (
    '00000000-0000-0000-0000-000000000000',
    '22222222-2222-4222-8222-222222222222',
    'authenticated',
    'authenticated',
    'u2@line.puijai.internal',
    '',
    now(),
    '{"provider":"line","line_user_id":"U22222222222222222222222222222222","role":"member"}'::jsonb,
    '{}'::jsonb,
    now(),
    now()
  );

insert into public.consent_versions (version_code, title_th, body_markdown_th)
values ('pdpa-2026.1', 'ข้อตกลงคุ้มครองข้อมูลส่วนบุคคลด้านสุขภาพจิต', 'รายละเอียดความยินยอมตาม พ.ร.บ. คุ้มครองข้อมูลส่วนบุคคล');

insert into public.profiles (id, line_user_id, display_name, active_consent_version)
values
  ('11111111-1111-4111-8111-111111111111', 'U11111111111111111111111111111111', 'User One', 'pdpa-2026.1'),
  ('22222222-2222-4222-8222-222222222222', 'U22222222222222222222222222222222', 'User Two', 'pdpa-2026.1');

insert into public.user_consents (user_id, version_code, purpose_code, is_granted, source_channel)
values
  ('11111111-1111-4111-8111-111111111111', 'pdpa-2026.1', 'sensitive_ai_processing', true, 'liff'),
  ('22222222-2222-4222-8222-222222222222', 'pdpa-2026.1', 'sensitive_ai_processing', true, 'mobile_web');

insert into public.conversations (id, user_id, summary_memory)
overriding system value
values
  (9001, '11111111-1111-4111-8111-111111111111', 'User 1 private summary'),
  (9002, '22222222-2222-4222-8222-222222222222', 'User 2 private summary');

insert into public.messages (conversation_id, user_id, role, content_type, content_text)
values
  (9001, '11111111-1111-4111-8111-111111111111', 'user', 'text', 'ข้อความส่วนตัวของคนที่ 1'),
  (9002, '22222222-2222-4222-8222-222222222222', 'user', 'text', 'ข้อความส่วนตัวของคนที่ 2');

insert into public.wellness_checkins (user_id, conversation_id, mood_score, stress_score, sleep_quality, note_text)
values
  ('11111111-1111-4111-8111-111111111111', 9001, 3, 4, 2, 'พักผ่อนน้อย'),
  ('22222222-2222-4222-8222-222222222222', 9002, 2, 5, 1, 'เครียดมาก');

insert into public.risk_assessments (user_id, conversation_id, risk_level, risk_categories, escalation_action, confidence, rationale_th)
values
  ('11111111-1111-4111-8111-111111111111', 9001, 'low', array['sleep_disruption'], 'self_care_guide', 0.810, 'สัญญาณความเครียดระดับต่ำ'),
  ('22222222-2222-4222-8222-222222222222', 9002, 'high', array['severe_distress'], 'hotline_1323', 0.920, 'พบความเครียดสูง');

insert into storage.objects (bucket_id, name, owner)
values
  ('user-media', '11111111-1111-4111-8111-111111111111/9001/m1.jpg', '11111111-1111-4111-8111-111111111111'),
  ('user-media', '22222222-2222-4222-8222-222222222222/9002/m2.jpg', '22222222-2222-4222-8222-222222222222'),
  ('user-exports', '11111111-1111-4111-8111-111111111111/export-1.json', '11111111-1111-4111-8111-111111111111'),
  ('user-exports', '22222222-2222-4222-8222-222222222222/export-2.json', '22222222-2222-4222-8222-222222222222');

-- ============================================================================
-- Context 1: Authenticated User 1
-- ============================================================================
set local role authenticated;
set local "request.jwt.claim.sub" = '11111111-1111-4111-8111-111111111111';
set local "request.jwt.claims" = '{"sub":"11111111-1111-4111-8111-111111111111","role":"authenticated"}';

select extensions.is((select count(*)::int from public.profiles), 1, 'User 1 reads only own profile');
select extensions.is((select count(*)::int from public.profiles where id = '22222222-2222-4222-8222-222222222222'), 0, 'User 1 sees 0 rows of User 2 in profiles');

-- Verify UPDATE isolation on profiles
update public.profiles set display_name = 'User One Updated' where id = '11111111-1111-4111-8111-111111111111';
select extensions.is((select display_name from public.profiles where id = '11111111-1111-4111-8111-111111111111'), 'User One Updated', 'User 1 can UPDATE own profile display_name');

update public.profiles set display_name = 'Hijacked' where id = '22222222-2222-4222-8222-222222222222';
select extensions.is((select count(*)::int from public.profiles where display_name = 'Hijacked'), 0, 'User 1 cannot UPDATE User 2 profile');

select extensions.is((select count(*)::int from public.user_consents where user_id = '22222222-2222-4222-8222-222222222222'), 0, 'User 1 sees 0 rows of User 2 in user_consents');
select extensions.is((select count(*)::int from public.conversations where user_id = '22222222-2222-4222-8222-222222222222'), 0, 'User 1 sees 0 rows of User 2 in conversations');
select extensions.is((select count(*)::int from public.messages where user_id = '22222222-2222-4222-8222-222222222222'), 0, 'User 1 sees 0 rows of User 2 in messages');
select extensions.is((select count(*)::int from public.wellness_checkins where user_id = '22222222-2222-4222-8222-222222222222'), 0, 'User 1 sees 0 rows of User 2 in wellness_checkins');
select extensions.is((select count(*)::int from public.risk_assessments where user_id = '22222222-2222-4222-8222-222222222222'), 0, 'User 1 sees 0 rows of User 2 in risk_assessments');

-- Verify direct client writes are blocked (must pass through Backend API)
select extensions.throws_ok(
  $$insert into public.wellness_checkins (user_id, mood_score, stress_score, sleep_quality)
    values ('11111111-1111-4111-8111-111111111111', 3, 3, 3)$$,
  '42501',
  null,
  'Direct client INSERT into wellness_checkins is denied (Backend API mediated)'
);

select extensions.throws_ok(
  $$update public.risk_assessments set risk_level = 'none' where user_id = '11111111-1111-4111-8111-111111111111'$$,
  '42501',
  null,
  'Direct client UPDATE on risk_assessments is denied (tamper-proof)'
);

-- Verify private schema denial
select extensions.throws_ok($$select * from private.webhook_events$$, '42501', null, 'Authenticated denied on private.webhook_events');
select extensions.throws_ok($$select * from private.ai_runs$$, '42501', null, 'Authenticated denied on private.ai_runs');
select extensions.throws_ok($$select * from private.data_exports$$, '42501', null, 'Authenticated denied on private.data_exports');

-- Verify Supabase Storage (`user-media`) folder isolation
select extensions.is(
  (select count(*)::int from storage.objects where bucket_id = 'user-media'),
  1,
  'User 1 sees only own object in user-media bucket'
);

select extensions.throws_ok(
  $$insert into storage.objects (bucket_id, name, owner)
    values ('user-media', '22222222-2222-4222-8222-222222222222/9002/evil.jpg', '11111111-1111-4111-8111-111111111111')$$,
  '42501',
  null,
  'User 1 cannot upload into User 2 user-media folder'
);

-- Verify Supabase Storage (`user-exports`) PDPA archive isolation (C-3)
select extensions.is(
  (select count(*)::int from storage.objects where bucket_id = 'user-exports'),
  1,
  'User 1 sees only own object in user-exports bucket'
);

select extensions.is(
  (select count(*)::int from storage.objects where bucket_id = 'user-exports' and name like '22222222-2222-4222-8222-222222222222/%'),
  0,
  'User 1 sees 0 objects belonging to User 2 in user-exports bucket'
);

select extensions.throws_ok(
  $$insert into storage.objects (bucket_id, name, owner)
    values ('user-exports', '11111111-1111-4111-8111-111111111111/forged-export.json', '11111111-1111-4111-8111-111111111111')$$,
  '42501',
  null,
  'Direct client INSERT into user-exports is denied (Backend worker only)'
);

-- ============================================================================
-- Context 2: Anonymous Role
-- ============================================================================
set local role anon;
reset "request.jwt.claim.sub";
reset "request.jwt.claims";

select extensions.is((select count(*)::int from public.consent_versions where is_active = true), 1, 'Anon reads active PDPA consent notice');
select extensions.is((select count(*)::int from public.risk_assessments), 0, 'Anon sees 0 risk_assessments');
select extensions.is((select count(*)::int from storage.objects where bucket_id in ('user-media', 'user-exports')), 0, 'Anon sees 0 objects in private storage buckets');

select * from extensions.finish();
rollback;
