"""Gate G-01 Static Foundation Validator for PUIJAI (v1.2 — Covers C-1, C-2, C-3).

NOTE: Static validation NEVER replaces live PostgreSQL / Supabase / E2E runtime testing.
Validates deterministically:
1. OpenAPI 3.1 contract completeness, internal $ref resolution, no DELETE requestBody,
   wellness-checkins linkage to /internal/v1/ai/assess-checkin, and ErrorEnvelope.
2. Internal Backend <-> AI Engine JSON Schema:
   - RespondRequest & RespondResponse (with confidence & risk_assessment)
   - AssessCheckinRequest & AssessCheckinResponse (C-2)
   - IngestRequest & IngestResponse
   - LINE payload bounds (<= 5 bubbles, Quick Reply label <= 20 chars)
3. PostgreSQL / Supabase Migrations (0001-0004):
   - 100% RLS coverage across all public & private tables
   - Zero deprecated auth.role() or raw_user_meta_data authz
   - All auth.uid() calls wrapped in `(select auth.uid())`
   - Paired USING + WITH CHECK on all FOR UPDATE policies
   - Zero unindexed non-PK Foreign Key columns
   - Thai Hybrid RAG: search_tokens + gin_trgm_ops present
   - Zero assumed hardcoded vector dimensions (no halfvec(N) / vector(N))
   - Composite PK on private.idempotency_keys (user_id, endpoint, key_uuid)
   - C-1: Two-phase PDPA export cleanup preserves storage_path in purge_expired_operational_data()
     and defines mark_data_export_storage_deleted() + record_data_export_cleanup_failure()
4. C-3:
   - pgTAP RLS test covers user_consents, UPDATE profiles, wellness_checkins, risk_assessments,
     user-media, AND user-exports, and plan(N) matches exact assertion count
   - 100% 1-to-1 env var parity between .env.example and ARCHITECTURE_SPEC.md Section 7.2
   - PROJECT_BLUEPRINT.md explicitly binds all 8 slots (AI-01..AI-08) with zero premature APPROVED
   - WCAG 2.1 contrast ratios (>= 4.5:1) match .unslop/brief.md verbatim
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def srgb_channel(hex_two: str) -> float:
    c = int(hex_two, 16) / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = srgb_channel(h[0:2]), srgb_channel(h[2:4]), srgb_channel(h[4:6])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = relative_luminance(fg), relative_luminance(bg)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def check_openapi(errors: list[str]) -> str:
    path = ROOT / "docs" / "openapi.yaml"
    text = path.read_text(encoding="utf-8")

    if not text.startswith("openapi: 3.1.0"):
        errors.append("openapi.yaml must declare `openapi: 3.1.0` at line 1.")

    required_paths = [
        "/health/live:",
        "/health/ready:",
        "/api/v1/webhooks/line:",
        "/api/v1/auth/liff-session:",
        "/api/v1/consents/active:",
        "/api/v1/consents:",
        "/api/v1/me/summary:",
        "/api/v1/conversations/{public_id}/messages:",
        "/api/v1/chat/messages:",
        "/api/v1/wellness-checkins:",
        "/api/v1/me/data-export:",
        "/api/v1/me/data-export/{export_job_id}:",
        "/api/v1/me/account/erase:",
    ]
    for rp in required_paths:
        if rp not in text:
            errors.append(f"openapi.yaml missing required endpoint `{rp[:-1]}`")

    if re.search(r"^\s{4}delete:\s*\n(?:[\s\S]{0,600}?)^\s{6}requestBody:", text, flags=re.MULTILINE):
        errors.append("openapi.yaml must not attach a requestBody to an HTTP DELETE operation.")

    if "/internal/v1/ai/assess-checkin" not in text or "source_checkin_id" not in text:
        errors.append("C-2: openapi.yaml wellness-checkins must document /internal/v1/ai/assess-checkin & source_checkin_id linkage.")

    refs = re.findall(r'\$ref:\s*"#/components/(\w+)/(\w+)"', text)
    for section, name in refs:
        pattern = rf"^\s{{4}}{re.escape(name)}:"
        if not re.search(pattern, text, flags=re.MULTILINE):
            errors.append(f"Unresolved $ref #/components/{section}/{name} in openapi.yaml")

    return f"OpenAPI 3.1 verified ({len(required_paths)} endpoints, {len(refs)} $ref links, C-2 checkin linkage)"


def check_internal_ai_schema(errors: list[str]) -> str:
    path = ROOT / "docs" / "internal_ai_contract.schema.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    defs = data.get("$defs", {})
    for key in (
        "RespondRequest",
        "RespondResponse",
        "RiskAssessment",
        "OutboundMessage",
        "QuickReplyItem",
        "IngestRequest",
        "IngestResponse",
        "AssessCheckinRequest",
        "AssessCheckinResponse",
    ):
        if key not in defs:
            errors.append(f"internal_ai_contract.schema.json missing $defs.{key}")

    resp_props = defs.get("RespondResponse", {}).get("properties", {})
    if "confidence" not in resp_props or "risk_assessment" not in resp_props:
        errors.append("RespondResponse must define both `confidence` and `risk_assessment`.")

    if resp_props.get("reply_messages", {}).get("maxItems") != 5:
        errors.append("RespondResponse.reply_messages.maxItems must be 5 (LINE API limit).")

    # C-2 Checkin contract validation
    chk_req_props = defs.get("AssessCheckinRequest", {}).get("properties", {})
    chk_obj_props = chk_req_props.get("checkin", {}).get("properties", {})
    for field in ("checkin_id", "checkin_public_id", "mood_score", "stress_score", "sleep_quality"):
        if field not in chk_obj_props:
            errors.append(f"C-2: AssessCheckinRequest.checkin missing `{field}`.")

    chk_resp_props = defs.get("AssessCheckinResponse", {}).get("properties", {})
    for field in ("checkin_id", "risk_assessment", "ai_insight", "line_notification_messages", "citations", "metrics"):
        if field not in chk_resp_props:
            errors.append(f"C-2: AssessCheckinResponse missing `{field}`.")
    if chk_resp_props.get("line_notification_messages", {}).get("maxItems") != 5:
        errors.append("C-2: AssessCheckinResponse.line_notification_messages.maxItems must be 5.")

    if defs.get("QuickReplyItem", {}).get("properties", {}).get("label", {}).get("maxLength") != 20:
        errors.append("QuickReplyItem.label.maxLength must be 20 (LINE API limit).")

    return "Internal AI JSON Schema verified (Respond + AssessCheckin [C-2] + Ingest + RiskAssessment)"


def check_sql_migrations(errors: list[str]) -> str:
    mig_dir = ROOT / "database" / "migrations"
    sql_files = sorted(mig_dir.glob("*.sql"))
    if len(sql_files) < 4:
        errors.append("Expected at least 4 migration files (0001-0004) in database/migrations/.")
        return "Migration count failed"

    combined_raw = "\n".join(f.read_text(encoding="utf-8") for f in sql_files)
    no_block_comments = re.sub(r"/\*[\s\S]*?\*/", "", combined_raw)
    combined = re.sub(r"--[^\n]*", "", no_block_comments)
    lower_sql = combined.lower()

    # 1. Zero assumed hardcoded vector dimensions in active DDL
    if re.search(r"(?:halfvec|vector)\s*\(\s*\d+\s*\)", lower_sql):
        errors.append("Found assumed hardcoded vector/halfvec dimension in active SQL DDL.")

    # 2. Thai Hybrid RAG tokens & trigram index check
    if "search_tokens" not in lower_sql or "gin_trgm_ops" not in lower_sql:
        errors.append("Thai Hybrid RAG requires `search_tokens` and `gin_trgm_ops` index in migrations.")

    # 3. Composite PK on idempotency_keys
    if not re.search(r"primary\s+key\s*\(\s*user_id\s*,\s*endpoint\s*,\s*key_uuid\s*\)", lower_sql):
        errors.append("private.idempotency_keys must use composite PK (user_id, endpoint, key_uuid).")

    # 4. C-1: Two-phase PDPA export cleanup (preserve storage_path during purge + failure handling)
    for col in ("storage_cleanup_status", "cleanup_retry_count", "cleanup_last_error", "cleaned_up_at"):
        if col not in lower_sql:
            errors.append(f"C-1: private.data_exports missing `{col}` column.")

    mig4_raw = (mig_dir / "0004_retention_and_vector_notes.sql").read_text(encoding="utf-8")
    mig4_clean = re.sub(r"--[^\n]*", "", re.sub(r"/\*[\s\S]*?\*/", "", mig4_raw)).lower()

    purge_match = re.search(
        r"create\s+or\s+replace\s+function\s+private\.purge_expired_operational_data\(\)[\s\S]*?\$\$;",
        mig4_clean,
    )
    if not purge_match:
        errors.append("C-1: Missing private.purge_expired_operational_data() in 0004.")
    elif re.search(r"storage_path\s*=\s*null", purge_match.group(0)):
        errors.append("C-1 VIOLATION: purge_expired_operational_data() must NOT null storage_path before Worker deletion.")

    for fn in ("private.mark_data_export_storage_deleted", "private.record_data_export_cleanup_failure"):
        if fn not in mig4_clean:
            errors.append(f"C-1: Missing two-phase Worker cleanup function `{fn}` in 0004.")
        if f"revoke all on function {fn}" not in mig4_clean:
            errors.append(f"C-1: `{fn}` must revoke execute from public, anon, authenticated.")

    # 5. 100% RLS enablement across all public & private tables
    created_tables = set(
        re.findall(r"create\s+table\s+((?:public|private)\.[a-z0-9_]+)\s*\(", lower_sql)
    )
    rls_tables = set(
        re.findall(
            r"alter\s+table\s+((?:public|private)\.[a-z0-9_]+)\s+enable\s+row\s+level\s+security",
            lower_sql,
        )
    )
    missing_rls = created_tables - rls_tables
    if missing_rls:
        errors.append(f"Tables missing ENABLE ROW LEVEL SECURITY: {sorted(missing_rls)}")

    # 6. Ban deprecated auth.role() and unsafe raw_user_meta_data
    if "auth.role()" in lower_sql:
        errors.append("Deprecated `auth.role()` found in SQL; use `TO authenticated/anon`.")
    if "raw_user_meta_data" in lower_sql:
        errors.append("Unsafe `raw_user_meta_data` found in SQL migrations.")

    # 7. Verify every auth.uid() is wrapped inside `(select auth.uid())`
    total_uid = len(re.findall(r"auth\.uid\(\)", lower_sql))
    wrapped_uid = len(re.findall(r"\(\s*select\s+auth\.uid\(\)\s*\)", lower_sql))
    if total_uid == 0 or total_uid != wrapped_uid:
        errors.append(
            f"All auth.uid() calls must be wrapped as `(select auth.uid())`: total={total_uid}, wrapped={wrapped_uid}"
        )

    # 8. Verify every FOR UPDATE policy has both USING and WITH CHECK
    update_policies = list(
        re.finditer(r"(create\s+policy\s+\"([^\"]+)\"[\s\S]*?for\s+update[\s\S]*?;)", lower_sql)
    )
    for match in update_policies:
        stmt, pol_name = match.group(1), match.group(2)
        if "using" not in stmt or "with check" not in stmt:
            errors.append(f"UPDATE policy `{pol_name}` must include both USING and WITH CHECK.")

    # 9. Verify every non-PK Foreign Key column has a leading index
    indexed_leading_cols: set[tuple[str, str]] = set()
    for idx_match in re.finditer(
        r"create\s+index\s+[a-z0-9_]+\s+on\s+((?:public|private)\.[a-z0-9_]+)\s*\(\s*([a-z0-9_]+)",
        lower_sql,
    ):
        indexed_leading_cols.add((idx_match.group(1), idx_match.group(2)))

    fk_count = 0
    for tbl_match in re.finditer(
        r"create\s+table\s+((?:public|private)\.[a-z0-9_]+)\s*\(([\s\S]*?)\n\);",
        lower_sql,
    ):
        tbl_name, body = tbl_match.group(1), tbl_match.group(2)
        comp_pk = re.search(r"primary\s+key\s*\(\s*([a-z0-9_]+)", body)
        if comp_pk:
            indexed_leading_cols.add((tbl_name, comp_pk.group(1)))
        for line in body.splitlines():
            stripped = line.strip()
            if "references " in stripped and "primary key" not in stripped:
                col_name = stripped.split()[0]
                fk_count += 1
                if (tbl_name, col_name) not in indexed_leading_cols:
                    errors.append(f"Unindexed Foreign Key column: {tbl_name}.{col_name}")

    return (
        f"SQL & RLS static audit passed ({len(created_tables)} RLS tables, "
        f"{fk_count} indexed FKs, C-1 two-phase export cleanup verified, 0 assumed vector dims)"
    )


def check_c3_pgtap_matrix_blueprint(errors: list[str]) -> str:
    # C-3a: pgTAP coverage including user-exports and exact plan(N) assertion count
    pgtap_text = (ROOT / "database" / "tests" / "rls_isolation.test.sql").read_text(encoding="utf-8")
    pgtap_lower = pgtap_text.lower()
    for token in (
        "public.user_consents",
        "public.wellness_checkins",
        "public.risk_assessments",
        "storage.objects",
        "update public.profiles",
        "bucket_id = 'user-exports'",
        "direct client insert into user-exports is denied",
    ):
        if token not in pgtap_lower:
            errors.append(f"C-3: rls_isolation.test.sql missing coverage for `{token}`.")

    plan_match = re.search(r"extensions\.plan\((\d+)\)", pgtap_lower)
    actual_assertions = len(re.findall(r"select\s+extensions\.(?:is|throws_ok)\s*\(", pgtap_lower))
    if not plan_match or int(plan_match.group(1)) != actual_assertions:
        errors.append(
            f"C-3: pgTAP plan count mismatch: plan={plan_match.group(1) if plan_match else 'missing'}, actual={actual_assertions}"
        )

    # C-3b: 100% 1-to-1 parity between .env.example keys and ARCHITECTURE_SPEC.md Section 7.2
    arch_text = (ROOT / "docs" / "ARCHITECTURE_SPEC.md").read_text(encoding="utf-8")
    if "### 7.2 Environment & Secret Isolation Matrix" not in arch_text:
        errors.append("C-3: docs/ARCHITECTURE_SPEC.md missing Section 7.2.")
        sec72 = ""
    else:
        sec72 = arch_text.split("### 7.2 Environment & Secret Isolation Matrix", 1)[1]

    if "/internal/v1/ai/assess-checkin" not in arch_text:
        errors.append("C-2: docs/ARCHITECTURE_SPEC.md must document /internal/v1/ai/assess-checkin.")

    env_text = (ROOT / ".env.example").read_text(encoding="utf-8")
    if "LLM_PROVIDER=gemini" in env_text or "1536d" in env_text:
        errors.append(".env.example must not assume an unverified LLM/Embedding provider or 1536d vector size.")

    env_keys: list[str] = []
    for line in env_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key = stripped.split("=", 1)[0].strip()
        env_keys.append(key)
        if key.startswith("NEXT_PUBLIC_") and any(
            tok in key for tok in ("SECRET", "PRIVATE", "DATABASE", "API_KEY", "ACCESS_TOKEN")
        ):
            errors.append(f"Forbidden secret exposed in browser prefix: {key}")
        if f"`{key}`" not in sec72:
            errors.append(f"C-3: Environment variable `{key}` from .env.example missing in ARCHITECTURE_SPEC.md Section 7.2.")

    # C-3c: PROJECT_BLUEPRINT.md exact 8-model roster (IDs, names, roles) & zero premature APPROVED
    bp_text = (ROOT / "docs" / "PROJECT_BLUEPRINT.md").read_text(encoding="utf-8")
    expected_roster = [
        ("AI-01", "Gemini 4 Neon", "Project Manager"),
        ("AI-02", "Gemini 4 Carbon", "AI Architect"),
        ("AI-03", "Gemini 4 Argon", "Thai NLP Researcher"),
        ("AI-04", "Gemini 4 Hydrogen", "Lead Developer"),
        ("AI-05", "Gemini 3.8 Flash", "QA / Testing"),
        ("AI-06", "Claude Opus 5.5", "Principal Reviewer"),
        ("AI-07", "Claude Sonnet 5.5", "UX / Code Reviewer"),
        ("AI-08", "GPT-OSS 120B", "Independent Auditor"),
    ]
    if "PENDING_USER_ROSTER_BINDING" in bp_text:
        errors.append("C-3: PROJECT_BLUEPRINT.md still contains unresolved PENDING_USER_ROSTER_BINDING placeholder.")

    for slot_id, model_name, role_title in expected_roster:
        row_pattern = (
            rf"\|\s*\*\*{re.escape(slot_id)}\*\*\s*\|\s*\*\*{re.escape(model_name)}\*\*\s*\|\s*\*\*{re.escape(role_title)}\*\*\s*\|"
        )
        if not re.search(row_pattern, bp_text):
            errors.append(
                f"C-3: PROJECT_BLUEPRINT.md missing exact verified row `{slot_id}: {model_name} — {role_title}`."
            )

    readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
    if "Round-2 Review" in readme_text or "Draft v1.1" in readme_text:
        errors.append("README.md still contains stale Round-2 / v1.1 status references.")

    for fname, content in (("docs/PROJECT_BLUEPRINT.md", bp_text), ("docs/ARCHITECTURE_SPEC.md", arch_text)):
        if not re.search(r"\*\*Document Status:\*\*\s*`APPROVED BASELINE v1\.2", content):
            errors.append(f"{fname} must declare sealed `APPROVED BASELINE v1.2` status after Phase 0 sign-off.")

    brief_text = (ROOT / ".unslop" / "brief.md").read_text(encoding="utf-8")
    if "Round-2 Review" in brief_text or "v1.1" in brief_text.splitlines()[2]:
        errors.append(".unslop/brief.md contains stale Round-2 / v1.1 status reference.")
    pairs = [
        ("Primary on Warm Page", "#1f1b16", "#f7f4ee", 4.5, "15.60:1"),
        ("Secondary on Warm Page", "#5e554a", "#f7f4ee", 4.5, "6.66:1"),
        ("Muted on Warm Page", "#6e6559", "#f7f4ee", 4.5, "5.21:1"),
        ("Muted on Warm Card", "#6e6559", "#fdfbf7", 4.5, "5.54:1"),
        ("White on Forest Accent", "#ffffff", "#185c45", 4.5, "7.91:1"),
    ]
    for label, fg, bg, floor, expected_str in pairs:
        r = contrast_ratio(fg, bg)
        if r < floor:
            errors.append(f"WCAG contrast failure on {label}: {r:.2f}:1 < {floor}:1")
        if expected_str not in brief_text:
            errors.append(f".unslop/brief.md contrast figure mismatch: expected `{expected_str}` for {label}.")

    return (
        f"C-3 verified (pgTAP {actual_assertions}/{actual_assertions} assertions incl. user-exports, "
        f"{len(env_keys)}/{len(env_keys)} .env.example keys synced in Section 7.2, "
        f"{len(expected_roster)}/8 verified AI models + roles matched)"
    )


def main() -> int:
    errors: list[str] = []
    summaries = [
        check_openapi(errors),
        check_internal_ai_schema(errors),
        check_sql_migrations(errors),
        check_c3_pgtap_matrix_blueprint(errors),
    ]

    if errors:
        print("GATE G-01 STATIC VALIDATION FAILED:")
        for err in errors:
            print(f"  [FAIL] {err}")
        return 1

    print("GATE G-01 STATIC VALIDATION PASSED (STATIC ONLY — NOT LIVE RUNTIME PROOF):")
    for s in summaries:
        print(f"  [PASS] {s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
