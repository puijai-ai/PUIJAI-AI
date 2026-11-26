# PUIJAI — Embedding Retrieval Benchmark Results (`Phase 1 Experimental Execution`)

> **Document Status:** `DRAFT — EXPERIMENTAL BENCHMARK REPORT (AI-02 Gemini 4 Carbon), PENDING AI-01 PM REVIEW & USER APPROVAL`  
> **Governance Separation Declaration:**
> - **Candidate Tested:** `BAAI/bge-m3` (`1,024` dimensions — `ONNX INT8` and `Official FP32`)
> - **External API Baselines:** `BLOCKED_MISSING_API_KEY` (`GEMINI_API_KEY`, `GOOGLE_API_KEY`, `OPENAI_API_KEY`, `COHERE_API_KEY` are `NOT_SET` — **zero simulated or fabricated metrics**)
> - **Production Decision:** **NOT APPROVED FOR PRODUCTION YET** (`database/migrations/0005_vector_hnsw_index.sql` remains **NOT CREATED**)

---

## 1. Experimental Setup & Host Environment (`[VERIFIED: benchmark_summary.json]`)

| Parameter | Verified Value | Evidence Source |
| :--- | :--- | :--- |
| **Execution Date (UTC)** | `2026-11-26T12:32:21Z` (`INT8`) / `2026-11-26T13:22:08Z` (`FP32`) | `data/embedding_benchmark/results/benchmark_summary.json` |
| **OS & CPU** | `Windows-11-10.0.26300-SP0`, `12` logical cores (`AMD Ryzen 5 7535HS` 6C/12T, CPU-only) | `psutil` / `platform` |
| **Python & Runtime** | `Python 3.14.0`, `onnxruntime 1.32.0` (`CPUExecutionProvider`), `sentencepiece`, `pythainlp` (`newmm`) | `scripts/embedding_benchmark/providers.py` |
| **System Memory & Disk Constraint** | `15.31 GB` total RAM (`~2.5 GB` free physical, `~0.8 GB` Windows Virtual Commit headroom due to Drive `C:` `< 0.20 GB` free); all weights & temp files isolated on Drive `E:` (`~54.6 GB` free) | Host CIM / `Get-PSDrive` |
| **Isolation & Batch Discipline** | Sequential single-provider subprocesses (`run_single_provider.py`), `batch_size = 1`, `enable_cpu_mem_arena = False`, `session.disable_prepacking = "1"`, `session.use_external_initializer_file_buffers_directly = "1"` | `scripts/embedding_benchmark/providers.py:152-164` |
| **Synthetic Retrieval Corpus** | `40` Thai psychoeducation, crisis-support & PDPA privacy chunks (`DOC-001`..`DOC-040`, 10 categories, zero PII, zero real chat logs) — strictly separated from `AI-03`'s `docs/nlp/thai_golden_eval_set.v0.1.jsonl` | `data/embedding_benchmark/corpus.jsonl` |
| **Thai Query Suite & Ground Truth** | `30` queries (`Q-001`..`Q-030`) spanning `synonym` (คำพ้อง), `semantic_near` (ความหมายใกล้เคียง), `colloquial` (ภาษาพูด/ทับศัพท์), and `multi_sentence` (บริบทหลายประโยค), scored against graded relevance (`2`, `1`) | `data/embedding_benchmark/queries.jsonl`, `ground_truth.jsonl` |

---

## 2. Live Retrieval Quality Results: Dense vs. Hybrid RRF (`[VERIFIED: Live Run]`)

Hybrid Retrieval mirrors `0003_hybrid_rag_functions.sql` (`pythainlp` `newmm` + domain compound lexicon `search_tokens` BM25 + `pg_trgm` character 3-gram similarity `>= 0.15` fused with Dense cosine top-20 via Reciprocal Rank Fusion `rrf_k = 60`).

| Provider Key | Model Artifact | Status | Output Dim | Dense `Recall@5` | Dense `MRR@10` | Dense `nDCG@10` | Hybrid RRF `Recall@5` | Hybrid RRF `MRR@10` | Hybrid RRF `nDCG@10` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`bge_m3_onnx_int8`** | `Xenova/bge-m3` (`onnx/model_int8.onnx`) | `SUCCESS` | **`1024`** | **`0.8556`** | **`1.0000`** | **`0.9461`** | **`0.8278`** | **`1.0000`** | **`0.9426`** |
| **`bge_m3_fp32`** | `BAAI/bge-m3` (`onnx/model.onnx` + `model.onnx_data`) | `SUCCESS` | **`1024`** | **`0.8556`** | **`1.0000`** | **`0.9471`** | **`0.8111`** | **`1.0000`** | **`0.9385`** |
| `gemini_embedding_1536d` | `gemini-embedding-001` (`1536d`) | `BLOCKED_MISSING_API_KEY` | — | — | — | — | — | — | — |
| `gemini_embedding_3072d` | `gemini-embedding-001` (`3072d`) | `BLOCKED_MISSING_API_KEY` | — | — | — | — | — | — | — |
| `openai_text_embedding_3_large_1536d` | `text-embedding-3-large` (`1536d`) | `BLOCKED_MISSING_API_KEY` | — | — | — | — | — | — | — |
| `cohere_embed_v4_1536d` | `embed-v4.0` (`1536d`) | `BLOCKED_MISSING_API_KEY` | — | — | — | — | — | — | — |

### Key Retrieval Findings (`[VERIFIED]`)
1. **Zero Recall Degradation from INT8 Quantization:** `bge_m3_onnx_int8` achieves the **exact same Dense `Recall@5` (`0.8556`) and `MRR@10` (`1.0000` — 30/30 top-1 primary hit rate)** as `bge_m3_fp32`, with Dense `nDCG@10` within `0.0010` (`0.9461` vs. `0.9471`).
2. **Dense vs. Unweighted Hybrid RRF ($k=60$) Observation:** While unweighted RRF ($1/(60+r_{\text{sem}}) + 1/(60+r_{\text{lex}})$) preserves `MRR@10 = 1.0000` and `nDCG@10 >= 0.9385` (and protects exact hotline numbers like `1323` / `1669` and English terms), equal `1:1` rank weighting slightly lowers `Recall@5` (`0.8556 -> 0.8278` on INT8, `0.8556 -> 0.8111` on FP32) on colloquial/multi-sentence Thai queries where secondary relevant documents share few exact surface tokens. **Phase 2 Tuning Note:** Introducing dense-favoring RRF weights (e.g., `0.70 * rrf_sem + 0.30 * rrf_lex`) in a future SQL revision can retain exact-keyword safety without diluting secondary semantic recall.

---

## 3. Latency, Memory, Storage & Cost Measurements (`[VERIFIED: Live Run & Exact Formulas]`)

| Metric | `bge_m3_onnx_int8` (`SUCCESS`) | `bge_m3_fp32` (`SUCCESS`) | Relative Advantage (`INT8` vs `FP32`) |
| :--- | :---: | :---: | :--- |
| **Cold Session Load (`model_load_ms`)** | `2,088.22 ms` | `814.69 ms` | Both `< 2.1 s` cold initialization |
| **Corpus Embed Total (`40` docs)** | **`4,741.04 ms`** (`118.53 ms/doc`) | `9,553.66 ms` (`238.84 ms/doc`) | **`2.02x` faster ingestion throughput** |
| **Query Embed Latency `P50 / P95 / P99` (ms)** | **`68.85 / 102.37 / 121.34 ms`** | `134.08 / 196.94 / 219.24 ms` | **`1.92x` lower `P95` latency** (both `< 300 ms` target) |
| **Query Embed Mean Latency (ms)** | **`71.24 ms`** | `143.61 ms` | **`2.02x` faster mean query embedding** |
| **Hybrid End-to-End `P50 / P95 / P99` (ms)** | **`70.52 / 103.70 / 122.75 ms`** | `135.44 / 198.50 / 220.82 ms` | Thai `newmm` + trigram + RRF adds `~1.4 ms` |
| **Baseline Process RSS (`psutil`)** | `115.95 MB` | `116.21 MB` | Isolated worker baseline |
| **Peak Process RSS (`psutil`)** | **`499.84 MB`** | `1,358.32 MB` | **`2.72x` lower Peak RAM (`-858.48 MB`)** |
| **Model Delta RSS (`peak - baseline`)** | **`383.89 MB`** | `1,242.11 MB` | **`3.24x` smaller memory delta** |
| **On-Disk Model Artifact Size** | **`542.12 MB`** | `2,267.51 MB` (`2.11 GiB`) | **`4.18x` smaller container artifact** |
| **PostgreSQL `halfvec(1024)` Raw Bytes / Chunk `[CALCULATED]`** | `2,056 bytes` (`2.01 KB`) | `2,056 bytes` (`2.01 KB`) | `50%` smaller than `vector(1024)` (`4,104 B`) |
| **Projected Raw Vector Size (`10k` / `100k` chunks) `[CALCULATED]`** | `19.61 MB` / `196.08 MB` | `19.61 MB` / `196.08 MB` | Compatible with `halfvec` (`<=4000d`) & `vector` (`<=2000d`) |
| **API Token Cost / `100k` Queries (`~3.504M` tokens)** | **`$0.00`** (Self-hosted) | **`$0.00`** (Self-hosted) | Compare OpenAI `text-embedding-3-large` (`$0.13`/1M = `~$0.4555`/100k queries `[CALCULATED]`) |

---

## 4. Error & Blocker Logs for Unexecuted / Previously Failed Runs (`[VERIFIED]`)

### 4.1 Blocked External API Providers (`data/embedding_benchmark/results/*.json`)

| Provider Key | Recorded Status | Exact Logged Error Reason | Resolution Path |
| :--- | :---: | :--- | :--- |
| `gemini_embedding_1536d` | `BLOCKED_MISSING_API_KEY` | `GEMINI_API_KEY and GOOGLE_API_KEY are NOT_SET in environment.` | Supply valid non-production key in local `.env` and re-run `run_single_provider.py --provider gemini_embedding_1536d` |
| `gemini_embedding_3072d` | `BLOCKED_MISSING_API_KEY` | `GEMINI_API_KEY and GOOGLE_API_KEY are NOT_SET in environment.` | Supply valid non-production key in local `.env` and re-run `run_single_provider.py --provider gemini_embedding_3072d` |
| `openai_text_embedding_3_large_1536d` | `BLOCKED_MISSING_API_KEY` | `OPENAI_API_KEY is NOT_SET in environment.` | Supply valid non-production key in local `.env` and re-run `run_single_provider.py --provider openai_text_embedding_3_large_1536d` |
| `cohere_embed_v4_1536d` | `BLOCKED_MISSING_API_KEY` | `COHERE_API_KEY is NOT_SET in environment.` | Supply valid non-production key in local `.env` and re-run `run_single_provider.py --provider cohere_embed_v4_1536d` |

### 4.2 Resolved Engineering Issues During Local Benchmark Bring-Up
1. **`transformers` v5 `pytorch_model.bin` Block & Commit Charge Overflow:** Initial `AutoModel.from_pretrained("BAAI/bge-m3")` failed because `BAAI/bge-m3` ships `pytorch_model.bin` without `model.safetensors`, and importing `torch` + `2.27 GB` heap weights exceeded the host's `~800 MB` Windows Virtual Commit headroom (`C:` `< 0.20 GB` free prevents pagefile growth). **Fix:** Switched `bge_m3_fp32` to `BAAI/bge-m3`'s official ONNX FP32 export (`onnx/model.onnx` + `onnx/model.onnx_data`) and `sentencepiece` direct tokenization (verified bit-identical to `XLMRobertaTokenizer`).
2. **`onnxruntime` Inline Protobuf `bad allocation` on `model_int8.onnx`:** Loading a `542 MB` inline `.onnx` file allocated `~1.1 GB` private commit during weight prepacking. **Fix:** Implemented `scripts/embedding_benchmark/onnx_ext_splitter.py` (`64 KB`-aligned external `.onnx_data`) + `session.disable_prepacking = "1"` + `session.use_external_initializer_file_buffers_directly = "1"`, enabling zero-commit file-backed OS memory mapping for both `INT8` (`499.84 MB` Peak RSS) and `FP32` (`1,358.32 MB` Peak RSS).

---

## 5. Verification Boundary Summary (`Verified` vs. `Unverified`)

- **Verified (`[VERIFIED: Live Execution]`):**
  - `bge_m3_onnx_int8` and `bge_m3_fp32` end-to-end execution (`EXIT_CODE=0`), `actual_dimension = 1024`, Dense & Hybrid RRF (`Recall@5`, `MRR@10`, `nDCG@10`), CPU Latency (`P50/P95/P99`), and isolated `psutil` Peak RSS memory on `data/embedding_benchmark/` (`40` docs, `30` queries).
- **Blocked / Unverified (`[UNVERIFIED — BLOCKED]`):**
  - Live retrieval accuracy and network latency of `gemini-embedding-001`, `text-embedding-3-large`, and `embed-v4.0` (`BLOCKED_MISSING_API_KEY`).
  - Live PostgreSQL 17 `pgvector` HNSW `EXPLAIN (ANALYZE, BUFFERS)`, ANN-vs-Exact recall, and `pg_relation_size()` (`BLOCKED_NO_LOCAL_POSTGRES_DOCKER` — Drive `C:` has `< 0.20 GB` free; `0005_vector_hnsw_index.sql` intentionally **NOT CREATED** per governance rules).

