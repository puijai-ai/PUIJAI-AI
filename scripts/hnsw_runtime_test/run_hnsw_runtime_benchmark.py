"""Reproducible Runner for PUIJAI PostgreSQL 17 + pgvector halfvec(1024) HNSW Runtime Test.

Behavior:
1. Always runs read-only `env_preflight.py` first.
2. If Docker / PostgreSQL 17 / Disk / `TEST_DATABASE_URL` is blocked, STOPS before
   any fake/static substitution, records `STATUS: BLOCKED` with verified evidence
   in `logs/hnsw_runtime_run.json` and `logs/raw_sql_and_explain.log`, and exits.
3. When an isolated localhost PostgreSQL 17 instance (`TEST_DATABASE_URL`) and `psql`
   are available, executes `sql/01_isolated_hnsw_setup_and_verify.sql` (`10,000`
   synthetic rows, `EXPLAIN (ANALYZE, BUFFERS)`, Exact vs. HNSW Recall & P50/P95),
   verifies `Index Scan using knowledge_chunks_embedding_hnsw_1024_idx` in raw logs,
   and records `STATUS: COMPLETE`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from env_preflight import LOGS_DIR, run_preflight

SQL_FILE = Path(__file__).resolve().parent / "sql" / "01_isolated_hnsw_setup_and_verify.sql"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--allow-isolated-remote-test",
        action="store_true",
        help="Only permit non-localhost URL if database name ends with `_test_isolated`.",
    )
    args = parser.parse_args()

    preflight = run_preflight(allow_remote_isolated=args.allow_isolated_remote_test)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    raw_sql_log = LOGS_DIR / "raw_sql_and_explain.log"
    run_json = LOGS_DIR / "hnsw_runtime_run.json"

    if not preflight["ready_for_live_postgres"]:
        blocked_header = [
            f"=== PUIJAI POSTGRESQL 17 HNSW RUNTIME TEST LOG ({datetime.now(timezone.utc).isoformat()}) ===",
            "EXECUTION_STATUS: BLOCKED (NOT EXECUTED ON LIVE POSTGRESQL 17)",
            "REASON: Host environment failed mandatory pre-execution readiness check.",
            "ZERO runtime numbers or EXPLAIN ANALYZE outputs have been fabricated.",
            "",
            "VERIFIED BLOCKERS:",
        ]
        for idx, b in enumerate(preflight["blockers"], start=1):
            blocked_header.append(f"  [{idx}] {b}")
        blocked_header.extend(
            [
                "",
                f"QUEUED SQL SCRIPT (READY FOR EXECUTION ONCE UNBLOCKED): {SQL_FILE}",
                "--- SQL execution halted cleanly per Governance Rule: Stop & report BLOCKED ---",
            ]
        )
        raw_sql_log.write_text("\n".join(blocked_header) + "\n", encoding="utf-8")

        summary = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "status": "BLOCKED",
            "live_postgres_executed": False,
            "hnsw_index_scan_verified_at_runtime": False,
            "synthetic_records_inserted": 0,
            "preflight": preflight,
            "sql_script_path": str(SQL_FILE),
            "raw_log_path": str(raw_sql_log),
        }
        run_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(raw_sql_log.read_text(encoding="utf-8"))
        return 2

    psql_bin = preflight["cli_binaries"]["psql"]
    db_url = os.environ["TEST_DATABASE_URL"]
    if psql_bin == "MISSING":
        msg = "BLOCKED: `TEST_DATABASE_URL` is set, but `psql` client binary is MISSING on PATH."
        raw_sql_log.write_text(msg + "\n", encoding="utf-8")
        run_json.write_text(
            json.dumps(
                {
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "status": "BLOCKED",
                    "live_postgres_executed": False,
                    "error": msg,
                    "preflight": preflight,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(msg)
        return 2

    cmd = [
        psql_bin,
        db_url,
        "-X",
        "-a",
        "-v",
        "ON_ERROR_STOP=1",
        "-f",
        str(SQL_FILE),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    combined_log = (
        f"=== PUIJAI POSTGRESQL 17 HNSW LIVE SQL & EXPLAIN ANALYZE LOG ===\n"
        f"EXIT_CODE: {proc.returncode}\n\n"
        f"--- STDOUT ---\n{proc.stdout}\n"
        f"--- STDERR ---\n{proc.stderr}\n"
    )
    raw_sql_log.write_text(combined_log, encoding="utf-8")

    index_scan_used = (
        proc.returncode == 0
        and "Index Scan" in proc.stdout
        and "knowledge_chunks_embedding_hnsw_1024_idx" in proc.stdout
    )
    status = "COMPLETE" if (proc.returncode == 0 and index_scan_used) else "FAILED_RUNTIME"
    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "psql_exit_code": proc.returncode,
        "live_postgres_executed": True,
        "hnsw_index_scan_verified_at_runtime": index_scan_used,
        "synthetic_records_inserted": 10000 if proc.returncode == 0 else 0,
        "raw_log_path": str(raw_sql_log),
    }
    run_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[HNSW-RUNTIME] status={status} index_scan_verified={index_scan_used}")
    return 0 if status == "COMPLETE" else 1


if __name__ == "__main__":
    sys.exit(main())

