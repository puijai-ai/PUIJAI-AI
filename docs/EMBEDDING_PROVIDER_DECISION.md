# PUIJAI — Embedding Provider Candidate Analysis & Recommendation

> **Document Status:** `DRAFT — CANDIDATE RECOMMENDATION PROPOSAL (AI-02 Gemini 4 Carbon), NOT PRODUCTION APPROVED — PENDING AI-01 PM & USER SIGN-OFF`  
> **Strict Governance Notice:**
> - Per `AI-01` (Gemini 4 Neon) Project Governance Rules, **this document is a technical recommendation only and does NOT constitute `Production Approved` status**.
> - `database/migrations/0005_vector_hnsw_index.sql` remains **NOT CREATED** and **NOT DEPLOYED** until explicit approval from `AI-01` and the User.

---

## 1. Evidence-Based Comparison of Tested & Candidate Providers

All performance figures below come strictly from the verified live benchmark run recorded in [benchmark_summary.json](file:///e:/PUIJAI-AI/data/embedding_benchmark/results/benchmark_summary.json) and [EMBEDDING_BENCHMARK_RESULTS.md](file:///e:/PUIJAI-AI/docs/EMBEDDING_BENCHMARK_RESULTS.md). Untested external API providers are explicitly marked `BLOCKED_MISSING_API_KEY`.

| Criterion | `BAAI/bge-m3` ONNX INT8 (`bge_m3_onnx_int8`) `[VERIFIED LIVE]` | `BAAI/bge-m3` Official FP32 (`bge_m3_fp32`) `[VERIFIED LIVE]` | External Managed APIs (`Gemini` / `OpenAI` / `Cohere`) `[BLOCKED]` |
| :--- | :---: | :---: | :---: |
| **Execution Status** | **`SUCCESS`** | **`SUCCESS`** | `BLOCKED_MISSING_API_KEY` |
| **Output Vector Dimension** | **`1,024`** (`halfvec(1024)`) | **`1,024`** (`halfvec(1024)`) | `1,536` / `3,072` (Spec only — unmeasured) |
| **Thai Dense `Recall@5` / `MRR@10` / `nDCG@10`** | **`0.8556` / `1.0000` / `0.9461`** | **`0.8556` / `1.0000` / `0.9471`** | Unmeasured (`NOT_SET` API keys) |
| **Thai Hybrid RRF `Recall@5` / `MRR@10` / `nDCG@10`** | **`0.8278` / `1.0000` / `0.9426`** | **`0.8111` / `1.0000` / `0.9385`** | Unmeasured (`NOT_SET` API keys) |
| **Query Embed Latency `P50 / P95 / P99` (CPU)** | **`68.85 / 102.37 / 121.34 ms`** | `134.08 / 196.94 / 219.24 ms` | Unmeasured network RTT |
| **Peak Process RAM (`psutil` RSS)** | **`499.84 MB`** (`+383.89 MB` delta) | `1,358.32 MB` (`+1,242.11 MB` delta) | `~0 MB` local model weights |
| **Disk / Container Weight Size** | **`542.12 MB`** | `2,267.51 MB` (`2.11 GiB`) | `0 MB` local weights |
| **`pgvector` `halfvec` Storage / 10k Chunks** | **`19.61 MB`** (`2,056 B/chunk`) | **`19.61 MB`** (`2,056 B/chunk`) | `29.37 MB` (`1536d`) / `58.67 MB` (`3072d`) `[CALCULATED]` |
| **Per-Token API Cost (`100k` queries)** | **`$0.00`** | **`$0.00`** | `~$0.46` (`OpenAI` `\$0.13`/1M) `[CALCULATED]`; others pending tier check |
| **PDPA §26 Sensitive Health Data Posture** | **Strongest (100% in-VPC / local, zero 3rd-party transfer)** | **Strongest (100% in-VPC / local, zero 3rd-party transfer)** | Requires Stage-1 PII redaction + DPA / zero-retention audit before outbound call |

---

## 2. Recommended Provider & Deployment Architecture for PUIJAI (`AI-02` Proposal)

### Primary Recommendation (Pending `AI-01` & User Approval)
- **Model Family & Dimension:** **`BAAI/bge-m3` at `1,024` dense dimensions**, stored in PostgreSQL 17 as **`extensions.halfvec(1024)`** with `extensions.halfvec_cosine_ops`.
- **Recommended CPU / Container Runtime Variant:** **`bge_m3_onnx_int8` (`Xenova/bge-m3` `onnx/model_int8.onnx` with external `.onnx_data` memory-mapped initializers + direct `sentencepiece` tokenization)**.
- **Optional GPU Upgrade Path (Zero Re-Indexing Required):** Because `bge_m3_onnx_int8` is quantized from the exact same `BAAI/bge-m3` `1,024d` checkpoint as `bge_m3_fp32`, both share the same `extensions.halfvec(1024)` database schema.

### Why `bge_m3_onnx_int8` (`1,024d`) Best Fits PUIJAI
1. **Identical Top-Tier Thai Retrieval Quality:** Matches `bge_m3_fp32` on Dense `Recall@5` (`0.8556`) and `MRR@10` (`1.0000` across synonym, semantic-near, colloquial Thai-English code-switching, and multi-sentence context queries), with `nDCG@10` within `0.1%` (`0.9461` vs `0.9471`).
2. **LINE OA `replyToken` Latency Margin:** Query `P95` of **`102.37 ms`** (`P50 = 68.85 ms`) on a 6-core laptop CPU leaves ample budget inside the `ai-engine` response SLA without requiring dedicated GPU instances in Phase 1/MVP.
3. **2.72x Lower Peak RAM & 4.18x Smaller Image:** Peak RSS of **`499.84 MB`** (vs. `1,358.32 MB` for FP32) fits comfortably inside standard `1–2 GB` microservice containers and local developer machines.
4. **PDPA §26 By-Design Privacy:** User mental-health messages never leave PUIJAI's backend/VPC during RAG query embedding — eliminating an entire outbound third-party vendor data-transfer surface.
5. **Compact HNSW Footprint:** `1,024` dimensions require only `2,056 bytes/chunk` (`~19.61 MB` per `10,000` chunks) and sit safely below both `halfvec` (`4,000d`) and `vector` (`2,000d`) `pgvector` HNSW limits.

---

## 3. Key Trade-Offs, Limitations & Open Risks

1. **External API Baselines Remain Unmeasured (`PARTIAL BENCHMARK COVERAGE`):** Because `GEMINI_API_KEY`, `OPENAI_API_KEY`, and `COHERE_API_KEY` are currently `NOT_SET`, empirical head-to-head comparison against commercial API embeddings on this exact corpus has not yet been executed. If the team later supplies non-production keys, `scripts/embedding_benchmark/run_all.py` can benchmark them immediately without code changes.
2. **Unweighted RRF ($k=60$) Dilution on Purely Semantic Queries:** In live testing, unweighted `1:1` RRF slightly reduced `Recall@5` (`0.8556 -> 0.8278`) when secondary relevant documents lacked surface lexical overlap, while maintaining `MRR@10 = 1.0000`. When `0005` is eventually approved, `AI-02` recommends evaluating weighted RRF (`w_semantic = 0.7, w_lexical = 0.3`) on a larger corpus (`>= 150` chunks).
3. **Corpus Scale & Live PostgreSQL Index Verification Pending:** Current measurements used the `40`-chunk / `30`-query Phase 1 synthetic benchmark in Python (`numpy` exact cosine + `ThaiLexicalIndex`). Live PostgreSQL 17 HNSW `EXPLAIN (ANALYZE, BUFFERS)` and `pg_relation_size()` remain mandatory under `Gate G-04` once an isolated database environment is provisioned.

---

## 4. Required Approval Gate Before Production Lock (`Gate G-02 / G-04`)

Before changing status to `APPROVED` or creating `database/migrations/0005_vector_hnsw_index.sql`, `AI-01` (PM) and the User must confirm:
1. Whether to accept **`BAAI/bge-m3` (`1,024d`, `bge_m3_onnx_int8` primary CPU runtime)** based on the verified local benchmark, **OR** supply API keys (`GEMINI_API_KEY` / `OPENAI_API_KEY` / `COHERE_API_KEY`) to execute the remaining external API benchmarks first.
2. Whether to authorize creation of `database/migrations/0005_vector_hnsw_index.sql` (`extensions.halfvec(1024)` + `halfvec_cosine_ops`) once the isolated PostgreSQL 17 test environment (`Path A` on Drive `E:` or `Path B` isolated test project) is ready.

