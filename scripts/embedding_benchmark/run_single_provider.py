"""Isolated single-provider embedding benchmark worker.

Runs one embedding provider in a dedicated process so peak RSS memory (MB)
is accurately measured without cross-provider contamination.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

from metrics import (
    ThaiLexicalIndex,
    dense_rank_matrix,
    percentile_stats,
    rrf_fuse,
    summarize_metrics,
)
from providers import ProviderUnavailableError, get_provider

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "data" / "embedding_benchmark"
RESULTS_DIR = DATA_DIR / "results"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def current_rss_mb() -> float:
    return round(psutil.Process().memory_info().rss / (1024 * 1024), 2)


def run_benchmark(provider_key: str) -> dict:
    corpus = load_jsonl(DATA_DIR / "corpus.jsonl")
    queries = load_jsonl(DATA_DIR / "queries.jsonl")
    gt_rows = load_jsonl(DATA_DIR / "ground_truth.jsonl")
    ground_truth = {row["query_id"]: row["relevant_docs"] for row in gt_rows}

    doc_ids = [c["doc_id"] for c in corpus]
    doc_texts = [f"{c['title']} — {c['content']}" for c in corpus]
    lexical_index = ThaiLexicalIndex(doc_ids, doc_texts)

    provider = get_provider(provider_key)
    baseline_rss = current_rss_mb()
    peak_rss = baseline_rss

    result: dict = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "host": {
            "python": platform.python_version(),
            "os": platform.platform(),
            "cpu_count_logical": psutil.cpu_count(logical=True),
            "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
        },
        "dataset": {
            "corpus_count": len(corpus),
            "query_count": len(queries),
            "provenance": "synthetic_authored_retrieval_corpus_no_real_user_data",
        },
        "provider": provider.metadata(),
        "status": "UNKNOWN",
    }

    try:
        t0 = time.perf_counter()
        provider.load()
        load_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        peak_rss = max(peak_rss, current_rss_mb())

        # Embed full corpus
        t_corp0 = time.perf_counter()
        doc_matrix = provider.embed_texts(doc_texts, input_type="document")
        corpus_embed_ms = round((time.perf_counter() - t_corp0) * 1000.0, 2)
        peak_rss = max(peak_rss, current_rss_mb())

        actual_dim = int(doc_matrix.shape[1])

        # Warmup 2 queries (not counted in latency percentiles)
        for q in queries[:2]:
            _ = provider.embed_texts([q["query"]], input_type="query")
        peak_rss = max(peak_rss, current_rss_mb())

        # Timed per-query retrieval across all queries
        query_embed_latencies_ms: list[float] = []
        hybrid_total_latencies_ms: list[float] = []
        dense_rankings: dict[str, list[str]] = {}
        hybrid_rankings: dict[str, list[str]] = {}

        for q in queries:
            qid = q["query_id"]
            qtext = q["query"]

            tq0 = time.perf_counter()
            q_vec = provider.embed_texts([qtext], input_type="query")[0]
            q_embed_ms = (time.perf_counter() - tq0) * 1000.0
            query_embed_latencies_ms.append(q_embed_ms)

            dense_top = dense_rank_matrix(q_vec, doc_matrix, doc_ids, top_k=20)
            dense_rankings[qid] = [doc_id for doc_id, _ in dense_top[:10]]

            th0 = time.perf_counter()
            lex_top = lexical_index.rank(qtext, top_k=20, trgm_threshold=0.15)
            fused = rrf_fuse(dense_top, lex_top, rrf_k=60, top_k=10)
            hybrid_overhead_ms = (time.perf_counter() - th0) * 1000.0
            hybrid_total_latencies_ms.append(q_embed_ms + hybrid_overhead_ms)
            hybrid_rankings[qid] = fused
            peak_rss = max(peak_rss, current_rss_mb())

        # Storage requirement formulas for PostgreSQL pgvector `extensions.halfvec(D)` (2 bytes/dim + 8B header)
        halfvec_bytes_per_chunk = actual_dim * 2 + 8
        vector_f32_bytes_per_chunk = actual_dim * 4 + 8

        # Approximate token count for cost estimation (Thai chars ~ 2.5 chars/token conservative upper bound)
        est_corpus_tokens = int(sum(len(t) for t in doc_texts) / 2.5)
        est_100k_query_tokens = int(100_000 * (sum(len(q["query"]) for q in queries) / len(queries)) / 2.5)
        est_cost_100k_queries_usd = (
            round((est_100k_query_tokens / 1_000_000.0) * provider.pricing_usd_per_1m_tokens, 4)
            if provider.pricing_usd_per_1m_tokens is not None
            else None
        )

        result.update(
            {
                "status": "SUCCESS",
                "actual_dimension": actual_dim,
                "metrics": {
                    "dense": summarize_metrics(dense_rankings, ground_truth),
                    "hybrid_rrf": summarize_metrics(hybrid_rankings, ground_truth),
                },
                "latency": {
                    "model_load_ms": load_ms,
                    "corpus_embed_total_ms": corpus_embed_ms,
                    "corpus_embed_per_doc_ms": round(corpus_embed_ms / len(corpus), 2),
                    "query_embed": percentile_stats(query_embed_latencies_ms),
                    "hybrid_end_to_end": percentile_stats(hybrid_total_latencies_ms),
                },
                "memory": {
                    "baseline_rss_mb": baseline_rss,
                    "peak_rss_mb": peak_rss,
                    "delta_rss_mb": round(peak_rss - baseline_rss, 2),
                },
                "storage_calculated": {
                    "halfvec_bytes_per_chunk": halfvec_bytes_per_chunk,
                    "halfvec_10k_chunks_mb": round((halfvec_bytes_per_chunk * 10_000) / (1024**2), 2),
                    "halfvec_100k_chunks_mb": round((halfvec_bytes_per_chunk * 100_000) / (1024**2), 2),
                    "vector_f32_bytes_per_chunk": vector_f32_bytes_per_chunk,
                    "pgvector_halfvec_hnsw_compatible": actual_dim <= 4000,
                    "pgvector_vector_f32_hnsw_compatible": actual_dim <= 2000,
                },
                "cost_estimate": {
                    "pricing_usd_per_1m_tokens": provider.pricing_usd_per_1m_tokens,
                    "est_corpus_tokens": est_corpus_tokens,
                    "est_100k_queries_tokens": est_100k_query_tokens,
                    "est_cost_100k_queries_usd": est_cost_100k_queries_usd,
                    "note": provider.pricing_source_note,
                },
            }
        )
    except ProviderUnavailableError as exc:
        result.update({"status": exc.status_code, "error": exc.reason})
    except Exception as exc:  # noqa: BLE001
        import traceback

        result.update(
            {
                "status": "FAILED_RUNTIME",
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc()[-1500:],
                "peak_rss_at_failure_mb": max(peak_rss, current_rss_mb()),
            }
        )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = RESULTS_DIR / f"{provider_key}.json"
    out_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", required=True)
    args = parser.parse_args()
    res = run_benchmark(args.provider)
    print(json.dumps({"provider": args.provider, "status": res["status"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

