"""Orchestrator running all 5 PUIJAI embedding providers in isolated subprocesses."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
RESULTS_DIR = ROOT / "data" / "embedding_benchmark" / "results"
WORKER = Path(__file__).resolve().parent / "run_single_provider.py"

DEFAULT_PROVIDERS = [
    "bge_m3_onnx_int8",
    "bge_m3_fp32",
    "gemini_embedding_1536d",
    "gemini_embedding_3072d",
    "openai_text_embedding_3_large_1536d",
    "cohere_embed_v4_1536d",
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--providers", nargs="*", default=DEFAULT_PROVIDERS)
    parser.add_argument(
        "--aggregate-only",
        action="store_true",
        help="Aggregate existing per-provider JSON results without re-running completed workers.",
    )
    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    summary_rows: list[dict] = []

    for pkey in args.providers:
        res_file = RESULTS_DIR / f"{pkey}.json"
        if args.aggregate_only and res_file.exists():
            data = json.loads(res_file.read_text(encoding="utf-8"))
            summary_rows.append(data)
            print(f"  [AGG] {pkey}: {data.get('status')}", flush=True)
            continue

        print(f"[RUN] Spawning isolated worker for `{pkey}`...", flush=True)
        proc = subprocess.run(
            [sys.executable, str(WORKER), "--provider", pkey],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        if res_file.exists():
            data = json.loads(res_file.read_text(encoding="utf-8"))
        else:
            data = {
                "provider": {"provider_key": pkey},
                "status": "FAILED_SUBPROCESS",
                "error": proc.stderr.strip() or proc.stdout.strip() or f"exit_code={proc.returncode}",
            }
        summary_rows.append(data)
        print(f"  -> {pkey}: {data.get('status')}", flush=True)

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "providers_tested": len(summary_rows),
        "results": summary_rows,
    }
    summary_path = RESULTS_DIR / "benchmark_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] Saved aggregated benchmark summary to {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

