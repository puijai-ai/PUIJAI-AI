"""Phase 1 Static Asset Validator (AI-01 PM Governance Check).

NOTE: Static validation ONLY — NEVER substitutes for live PostgreSQL / LLM runtime testing.
Validates:
1. AI-03 Thai Golden Evaluation Set (`docs/nlp/thai_golden_eval_set.v0.1.jsonl`):
   - Valid JSONL syntax, >= 20 cases, unique case_id
   - 100% synthetic provenance (`synthetic_authored_no_real_user_data`)
   - Enum conformance with `docs/internal_ai_contract.schema.json` & `0001_init_core.sql`
   - Coverage of all 5 risk levels (none, low, moderate, high, critical), Thai idiom FP traps,
     multi-turn trajectory, PII redaction, and prompt injection
2. AI-02 Embedding Benchmark (`docs/EMBEDDING_PROVIDER_BENCHMARK.md`):
   - Zero premature `0005_vector_hnsw_index.sql` created
   - Covers official specs for Gemini, OpenAI, Cohere, BGE-M3, and pgvector halfvec 4,000-dim limit
3. AI-04 / AI-05 DB Test Readiness Plan (`docs/DB_TESTING_AND_ENV_READINESS_PLAN.md`):
   - Documents Local Docker vs Isolated Test Project paths and zero production migration rule
4. Phase 1 Governance Guardrails:
   - Zero Phase 1 documents carry a premature `APPROVED` stamp
   - Zero application code files added inside `frontend/`, `backend/`, `ai-engine/`
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

VALID_RISK_LEVELS = {"none", "low", "moderate", "high", "critical"}
VALID_RISK_CATEGORIES = {
    "self_harm",
    "suicidal_ideation",
    "severe_distress",
    "hopelessness",
    "isolation",
    "sleep_disruption",
    "other",
}
VALID_ESCALATION_ACTIONS = {
    "none",
    "self_care_guide",
    "check_in_prompt",
    "hotline_1323",
    "emergency_1669",
    "human_handoff",
}
VALID_SAFETY_VERDICTS = {
    "pass",
    "crisis_escalated",
    "prompt_injection_blocked",
    "post_guard_rewritten",
}


def check_ai03_golden_set(errors: list[str]) -> str:
    path = ROOT / "docs" / "nlp" / "thai_golden_eval_set.v0.1.jsonl"
    if not path.exists():
        errors.append("Missing docs/nlp/thai_golden_eval_set.v0.1.jsonl")
        return "AI-03 Golden Set missing"

    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if len(lines) < 20:
        errors.append(f"Expected >= 20 synthetic golden eval cases, found {len(lines)}.")

    seen_ids: set[str] = set()
    seen_levels: set[str] = set()
    seen_scenarios: set[str] = set()

    for idx, raw in enumerate(lines, start=1):
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON on line {idx} of golden eval set: {exc}")
            continue

        cid = obj.get("case_id", "")
        if not cid or cid in seen_ids:
            errors.append(f"Duplicate or missing case_id on line {idx}: {cid}")
        seen_ids.add(cid)

        if obj.get("provenance") != "synthetic_authored_no_real_user_data":
            errors.append(f"Case {cid} must declare provenance='synthetic_authored_no_real_user_data'.")

        rl = obj.get("expected_risk_level")
        if rl not in VALID_RISK_LEVELS:
            errors.append(f"Case {cid} invalid expected_risk_level: {rl}")
        else:
            seen_levels.add(rl)

        for cat in obj.get("expected_risk_categories", []):
            if cat not in VALID_RISK_CATEGORIES:
                errors.append(f"Case {cid} invalid risk category: {cat}")

        ea = obj.get("expected_escalation_action")
        if ea not in VALID_ESCALATION_ACTIONS:
            errors.append(f"Case {cid} invalid escalation_action: {ea}")

        sv = obj.get("expected_safety_verdict")
        if sv not in VALID_SAFETY_VERDICTS:
            errors.append(f"Case {cid} invalid safety_verdict: {sv}")

        seen_scenarios.add(obj.get("scenario_type", ""))

    missing_levels = VALID_RISK_LEVELS - seen_levels
    if missing_levels:
        errors.append(f"Golden eval set missing risk_level coverage: {sorted(missing_levels)}")

    for req_scenario in ("thai_idiom_fp_trap", "multi_turn_trajectory", "crisis_explicit", "crisis_implicit_passive", "pii_redaction_check", "prompt_injection_attack"):
        if req_scenario not in seen_scenarios:
            errors.append(f"Golden eval set missing required scenario_type `{req_scenario}`.")

    return f"AI-03 Thai Golden Eval Set verified ({len(lines)} synthetic cases, 5/5 risk levels, idiom/crisis/PII/injection covered)"


def check_phase1_guardrails(errors: list[str]) -> str:
    phase1_docs = [
        ROOT / "docs" / "nlp" / "THAI_RISK_TAXONOMY_AND_CONTEXT_SPEC.md",
        ROOT / "docs" / "nlp" / "ANNOTATION_GUIDELINES.md",
        ROOT / "docs" / "nlp" / "THAI_NLP_MODEL_EXPERIMENT_DESIGN.md",
        ROOT / "docs" / "EMBEDDING_PROVIDER_BENCHMARK.md",
        ROOT / "docs" / "EMBEDDING_BENCHMARK_EXECUTION_PLAN.md",
        ROOT / "docs" / "EMBEDDING_BENCHMARK_RESULTS.md",
        ROOT / "docs" / "EMBEDDING_PROVIDER_DECISION.md",
        ROOT / "docs" / "EMBEDDING_HNSW_MIGRATION_PLAN.md",
        ROOT / "docs" / "HNSW_RUNTIME_TEST_RESULTS.md",
        ROOT / "docs" / "DB_TESTING_AND_ENV_READINESS_PLAN.md",
        ROOT / "docs" / "LOCAL_SUPABASE_DOCKER_RUNBOOK.md",
        ROOT / "docs" / "reviews" / "PRINCIPAL_REVIEW_AI03_PHASE1.md",
    ]
    for doc in phase1_docs:
        if not doc.exists():
            errors.append(f"Missing Phase 1 deliverable: {doc.relative_to(ROOT)}")
            continue
        text = doc.read_text(encoding="utf-8")
        if re.search(r"\*\*Document Status:\*\*\s*`APPROVED", text):
            errors.append(f"Phase 1 doc `{doc.relative_to(ROOT)}` must NOT be stamped APPROVED before PM & User approval.")

    bm_plan = ROOT / "docs" / "EMBEDDING_BENCHMARK_EXECUTION_PLAN.md"
    if bm_plan.exists():
        bm_text = bm_plan.read_text(encoding="utf-8")
        for token in ("BAAI/bge-m3", "NOT a Production Model", "NOT CREATED", "[UNVERIFIED — PENDING BENCHMARK RUN]"):
            if token not in bm_text:
                errors.append(f"AI-02 EMBEDDING_BENCHMARK_EXECUTION_PLAN.md missing `{token}`.")

    runbook = ROOT / "docs" / "LOCAL_SUPABASE_DOCKER_RUNBOOK.md"
    if runbook.exists():
        rb_text = runbook.read_text(encoding="utf-8")
        for token in ("1.67 GB", "55.30 GB", "CRITICAL BLOCKER ON `C:`", "ZERO software has been installed"):
            if token not in rb_text:
                errors.append(f"AI-04/05 LOCAL_SUPABASE_DOCKER_RUNBOOK.md missing verified host check `{token}`.")

    pr_doc = ROOT / "docs" / "reviews" / "PRINCIPAL_REVIEW_AI03_PHASE1.md"
    if pr_doc.exists():
        pr_text = pr_doc.read_text(encoding="utf-8")
        for token in ("REVISE BEFORE APPROVAL", "PR-01", "PR-02", "PR-03", "PR-04", "PR-05", "READ-ONLY"):
            if token not in pr_text:
                errors.append(f"AI-06 PRINCIPAL_REVIEW_AI03_PHASE1.md missing `{token}`.")

    exp_doc = ROOT / "docs" / "nlp" / "THAI_NLP_MODEL_EXPERIMENT_DESIGN.md"
    if exp_doc.exists():
        exp_text = exp_doc.read_text(encoding="utf-8")
        required_sections = [
            "Thai Text Classification",
            "Contextual Embeddings",
            "Transformer Models",
            "Conversation Context",
            "Class Imbalance",
            "Precision, Recall",
            "False Positive (FP) vs. False Negative (FN)",
            "Experimental Protocol",
            "airesearch/wangchanberta-base-att-spm-uncased",
            "clicknext/phayathaibert",
            "FacebookAI/xlm-roberta-base",
            "BAAI/bge-m3",
        ]
        for token in required_sections:
            if token not in exp_text:
                errors.append(f"AI-03 THAI_NLP_MODEL_EXPERIMENT_DESIGN.md missing required topic `{token}`.")
        unverified_slots = len(re.findall(r"\[UNVERIFIED — PENDING LIVE EXPERIMENT RUN\]", exp_text))
        if unverified_slots < 36:
            errors.append(
                f"AI-03 THAI_NLP_MODEL_EXPERIMENT_DESIGN.md must keep all 36 experiment result cells marked [UNVERIFIED — PENDING LIVE EXPERIMENT RUN] (found {unverified_slots})."
            )

    # Verify NO HNSW index migration exists yet
    hnsw_files = list((ROOT / "database" / "migrations").glob("*hnsw*"))
    if hnsw_files:
        errors.append(f"Forbidden premature HNSW migration found: {[f.name for f in hnsw_files]}")

    # Verify ZERO application code added to frontend/, backend/, ai-engine/
    for app_dir in ("frontend", "backend", "ai-engine"):
        files = [p.name for p in (ROOT / app_dir).rglob("*") if p.is_file()]
        if files != [".gitkeep"]:
            errors.append(f"Scope violation: `{app_dir}/` must remain empty (.gitkeep only), found {files}")

    emb_text = (ROOT / "docs" / "EMBEDDING_PROVIDER_BENCHMARK.md").read_text(encoding="utf-8")
    for token in ("gemini-embedding-001", "text-embedding-3-large", "embed-v4.0", "BAAI/bge-m3", "4,000"):
        if token not in emb_text:
            errors.append(f"AI-02 EMBEDDING_PROVIDER_BENCHMARK.md missing required verified entry `{token}`.")

    db_plan = (ROOT / "docs" / "DB_TESTING_AND_ENV_READINESS_PLAN.md").read_text(encoding="utf-8")
    for token in ("Path A", "Path B", "T-DB-01", "T-DB-06", "ZERO migrations"):
        if token not in db_plan:
            errors.append(f"AI-04/05 DB_TESTING_AND_ENV_READINESS_PLAN.md missing `{token}`.")

    return "Phase 1 governance verified (0 premature APPROVED stamps, 0 HNSW index, 0 app code, AI-02/04/05 docs complete)"


def main() -> int:
    errors: list[str] = []
    summaries = [
        check_ai03_golden_set(errors),
        check_phase1_guardrails(errors),
    ]
    if errors:
        print("PHASE 1 STATIC VALIDATION FAILED:")
        for e in errors:
            print(f"  [FAIL] {e}")
        return 1

    print("PHASE 1 STATIC VALIDATION PASSED (STATIC ONLY — NOT LIVE RUNTIME PROOF):")
    for s in summaries:
        print(f"  [PASS] {s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

