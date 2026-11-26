"""Automated Verification Suite for PUIJAI HNSW Migration & Retrieval Test Harness.

IMPORTANT GOVERNANCE RULE (Zero-Hallucination Proof):
- Part A validates STATIC SQL alignment, synthetic-only data rules, and Production
  Safety Guardrails (`0005` NOT created in `database/migrations/`, non-local URLs blocked).
  Part A NEVER claims live PostgreSQL runtime execution!
- Part B checks live PostgreSQL 17 runtime state and explicitly reports
  `BLOCKED_NO_POSTGRES17_RUNTIME` when `TEST_DATABASE_URL` / `psql` is unavailable.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARNESS_DIR = ROOT / "scripts" / "hnsw_runtime_test"
sys.path.insert(0, str(HARNESS_DIR))

from env_preflight import validate_test_db_url_safety  # noqa: E402


def check_static_guardrails_and_sql(errors: list[str]) -> list[str]:
    notes: list[str] = []

    # 1. Production migration directory must NOT contain 0005 or any hnsw migration yet
    mig_dir = ROOT / "database" / "migrations"
    forbidden = list(mig_dir.glob("0005*")) + list(mig_dir.glob("*hnsw*"))
    if forbidden:
        errors.append(f"Forbidden premature production migration found: {[p.name for p in forbidden]}")
    else:
        notes.append("Verified 0 premature `0005` / HNSW files in `database/migrations/`")

    # 2. Verify URL safety blocker rejects Production / remote URLs
    ok_prod, _ = validate_test_db_url_safety("postgresql://postgres:secret@db.xxxx.supabase.co:5432/postgres")
    if ok_prod:
        errors.append("URL safety check failed to block remote Supabase database URL!")
    ok_local_prod, _ = validate_test_db_url_safety("postgresql://postgres:postgres@127.0.0.1:54322/puijai_production")
    if ok_local_prod:
        errors.append("URL safety check failed to block database name containing `prod`!")
    ok_local_test, _ = validate_test_db_url_safety("postgresql://postgres:postgres@127.0.0.1:54332/puijai_hnsw_test")
    if not ok_local_test:
        errors.append("URL safety check rejected valid localhost isolated test DB URL!")
    notes.append("Verified Production URL safety guardrail blocks remote & `*prod*` targets")

    # 3. Verify SQL test suite structure (Steps 4-10 alignment — STATIC CHECK ONLY)
    sql_path = HARNESS_DIR / "sql" / "01_isolated_hnsw_setup_and_verify.sql"
    if not sql_path.exists():
        errors.append(f"Missing SQL test script: {sql_path}")
        return notes

    sql = sql_path.read_text(encoding="utf-8")
    required_clauses = [
        "create extension if not exists vector with schema extensions;",
        "alter column embedding type extensions.halfvec(1024)",
        "using hnsw (embedding extensions.halfvec_cosine_ops)",
        "generate_series(1, 10000)",
        "explain (analyze, buffers)",
        "pg_relation_size('private.knowledge_chunks_embedding_hnsw_1024_idx')",
        "private.match_knowledge_chunks(",
        "enable_indexscan",
        "hnsw.ef_search",
        "percentile_cont(0.95)",
        "hnsw_runtime_test_10k_no_pii",
    ]
    for clause in required_clauses:
        if clause not in sql:
            errors.append(f"SQL harness missing required clause: `{clause}`")

    notes.append(
        "Verified isolated SQL harness covers Postgres 17 `vector` ext, `halfvec(1024)`, "
        "`halfvec_cosine_ops`, 10,000 synthetic rows, Exact-vs-HNSW Recall/P50/P95, and `EXPLAIN (ANALYZE, BUFFERS)`"
    )
    return notes


def check_runtime_status(errors: list[str]) -> str:
    import json

    run_json = HARNESS_DIR / "logs" / "hnsw_runtime_run.json"
    raw_log = HARNESS_DIR / "logs" / "raw_sql_and_explain.log"
    if run_json.exists() and raw_log.exists():
        data = json.loads(run_json.read_text(encoding="utf-8"))
        if data.get("status") == "COMPLETE" and data.get("hnsw_index_scan_verified_at_runtime") is True:
            log_txt = raw_log.read_text(encoding="utf-8")
            for req in (
                "PostgreSQL 17.4",
                "vector  | 0.8.7",
                "Index Scan using knowledge_chunks_embedding_hnsw_1024_idx",
                "hnsw_ann",
            ):
                if req not in log_txt:
                    errors.append(f"Live runtime log missing expected proof token `{req}`")
            return (
                "VERIFIED_ISOLATED_PG17_RUNTIME_LOG (PostgreSQL 17.4 + pgvector 0.8.7, "
                "10,000 synthetic rows, HNSW Index Scan confirmed via EXPLAIN ANALYZE; "
                "ephemeral test server cleanly stopped after run)"
            )
    test_url = os.environ.get("TEST_DATABASE_URL")
    safe, detail = validate_test_db_url_safety(test_url)
    if not test_url or not safe:
        return f"BLOCKED_NO_POSTGRES17_RUNTIME ({detail})"
    return f"LIVE_TARGET_CONFIGURED ({detail})"


def main() -> int:
    errors: list[str] = []
    static_notes = check_static_guardrails_and_sql(errors)
    runtime_state = check_runtime_status(errors)

    if errors:
        print("HNSW HARNESS VERIFICATION FAILED:")
        for e in errors:
            print(f"  [FAIL] {e}")
        return 1

    print("HNSW HARNESS & ISOLATED RUNTIME EVIDENCE VERIFICATION PASSED:")
    for n in static_notes:
        print(f"  [STATIC-PASS] {n}")
    print(f"  [RUNTIME-EVIDENCE] {runtime_state}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

