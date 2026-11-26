# PUIJAI — Embedding Benchmark Execution Plan (`Candidate #1: BAAI/bge-m3`, `1,024d`)

> **Document Status:** `DRAFT — PHASE 1 BENCHMARK PLAN (AI-02 Gemini 4 Carbon), PENDING LIVE BENCHMARK EXECUTION, PM REVIEW & USER APPROVAL`  
> **Governance Separation Rule:**
> - **Experimental Candidate #1:** `BAAI/bge-m3` (`1,024` dense dimensions) — **NOT a Production Model yet**.
> - **Benchmark Result:** `[UNVERIFIED — PENDING LIVE BENCHMARK RUN]`
> - **Production Decision:** **LOCKED** (`0005_vector_hnsw_index.sql` and HNSW index remain **NOT CREATED** until live benchmark results are submitted and explicitly approved by the user).

---

## 1. Benchmark Objective & Scope
Empirically evaluate **`BAAI/bge-m3` (`1,024` dims)** as the primary self-hosted Thai retrieval candidate against managed multilingual baselines (`gemini-embedding-001` at `3,072d` & `1,536d`, `text-embedding-3-large` at `1,536d`, and `embed-v4.0` at `1,536d`) across **5 quantitative dimensions**:
1. **Thai Retrieval Quality** (`Recall@5`, `MRR@10`, `nDCG@10`)
2. **End-to-End & Query Embedding Latency** ($P_{50}, P_{95}, P_{99}$ in ms)
3. **Host Memory Footprint** (Peak Process `RSS` in MB/GB — CPU FP32 vs. ONNX INT8 quantized vs. API client)
4. **PostgreSQL `extensions.halfvec` Storage & Index Footprint** (KB per chunk & projected 10k / 100k chunks)
5. **Thai Hybrid RAG Lift** (Dense-Only vs. Dense + Thai `search_tokens` FTS + `pg_trgm` RRF in `private.match_knowledge_chunks`)

---

## 2. Thai Mental-Health Retrieval Benchmark Corpus Design (100% Synthetic / Public Official Guidelines)
- **Strict Ethics Rule:** Zero real user chat logs. The benchmark corpus uses **100% synthetic psychoeducation passages & official public Thai Department of Mental Health (`กรมสุขภาพจิต`) / crisis-helpline informational texts** (minimum `150–200` chunks of `400–600` tokens segmented with `pythainlp` `newmm` + domain compound lexicon).
- **Query Suite (`60–100` synthetic Thai retrieval queries — distinct from the `24`-case `thai_golden_eval_set.v0.1.jsonl` unit smoke suite):**
  - *Category A (Colloquial Thai Distress):* informal symptom queries (`"นอนไม่หลับมาหลายคืน ทำไงดี"`, `"หมดไฟเรื่องงาน ไม่อยากคุยกับใคร"`)
  - *Category B (Crisis & Bystander Support):* hotline & bystander guidance queries (`"เพื่อนส่งข้อความสั่งลา ต้องช่วยยังไง"`, `"โทรสายด่วนสุขภาพจิต 1323 เสียเงินไหม"`)
  - *Category C (Code-Switching & Typos):* mixed Thai-English & typo queries (`"panic attack หายใจไม่ทัน"`, `"อาการ burn out ต่างจากเครียดทั่วไปยังไง"`)
  - *Category D (Exact Keyword / Medical Term Queries):* testing where Hybrid RRF (`search_tokens` + `pg_trgm`) rescues dense-only misses.

---

## 3. Theoretical Storage Calculation vs. Live Measurements

> **Note:** Storage bytes below are `[CALCULATED THEORETICAL FORMULA]` for `pgvector` `extensions.halfvec` (`2 bytes/dim + 8 bytes header`). Actual on-disk table + HNSW index size MUST be measured live via `pg_total_relation_size()` after user approves running the isolated benchmark DB.

| Candidate Model | Dim ($D$) | Raw `halfvec(D)` Size / Chunk `[CALCULATED]` | Est. 10,000 Chunks Raw Vector `[CALCULATED]` | Local Model RAM Budget `[ASSUMED — TO MEASURE LIVE]` | Third-Party Text Transfer (PDPA §26) |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`BAAI/bge-m3` (Candidate #1 — FP32 CPU)** | `1,024` | `2,056 bytes` (`~2.01 KB`) | `~19.6 MB` | `~3.5–4.5 GB RSS` *(must check against host `3.54 GB` free RAM!)* | **None (Local / VPC)** |
| **`BAAI/bge-m3` (Candidate #1 — ONNX INT8 CPU)** | `1,024` | `2,056 bytes` (`~2.01 KB`) | `~19.6 MB` | `~0.8–1.4 GB RSS` *(recommended variant to benchmark on `16 GB` laptop)* | **None (Local / VPC)** |
| **`gemini-embedding-001` (Native)** | `3,072` | `6,152 bytes` (`~6.01 KB`) | `~58.7 MB` | `~0 MB` local model RAM | Outbound API (Stage-1 PII Mask required) |
| **`gemini-embedding-001` (Truncated + L2 Norm)** | `1,536` | `3,080 bytes` (`~3.01 KB`) | `~29.4 MB` | `~0 MB` local model RAM | Outbound API (Stage-1 PII Mask required) |
| **`embed-v4.0` / `text-embedding-3-large`** | `1,536` | `3,080 bytes` (`~3.01 KB`) | `~29.4 MB` | `~0 MB` local model RAM | Outbound API (Stage-1 PII Mask required) |

---

## 4. Benchmark Results Ledger (Strictly Unfilled — Zero Invented Metrics)

| Benchmark Run | Mode | `Recall@5` | `MRR@10` | `nDCG@10` | Embed $P_{95}$ Latency (ms) | Peak RAM (MB) | Measured DB Size (`pg_relation_size`) | Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `BM-BGE-FP32-DENSE` | `BAAI/bge-m3` FP32 Dense-Only | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `Pending` |
| `BM-BGE-FP32-HYBRID` | `BAAI/bge-m3` FP32 + Thai RRF | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `Pending` |
| `BM-BGE-INT8-HYBRID` | `BAAI/bge-m3` ONNX INT8 + Thai RRF | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `Pending` |
| `BM-GEM-3072-HYBRID` | `gemini-embedding-001` `3,072d` + Thai RRF | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `Pending` |
| `BM-GEM-1536-HYBRID` | `gemini-embedding-001` `1,536d` L2 + Thai RRF | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `Pending` |
| `BM-OAI-1536-HYBRID` | `text-embedding-3-large` `1,536d` + Thai RRF | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `[UNVERIFIED — PENDING BENCHMARK RUN]` | `Pending` |

---

## 5. Production Promotion Gate (Mandatory Conditions)
`BAAI/bge-m3` (`1,024d`) will ONLY be promoted from **Candidate** to **Production Model** (unlocking `0005_vector_hnsw_index.sql`) when ALL 4 criteria are evidenced and approved by PM (`AI-01`) + User:
1. Live `BM-BGE-*-HYBRID` achieves competitive or superior Thai `Recall@5` & `nDCG@10` vs. managed API baselines.
2. Query embedding $P_{95}$ latency fits inside the LINE `replyToken` SLA budget (`<= 300 ms` target per retrieval query on target deployment compute).
3. Peak RAM (`RSS`) fits cleanly inside target deployment memory (noting local laptop has only `3.54 GB` currently free out of `15.31 GB`, making ONNX INT8 benchmarking essential!).
4. Explicit user sign-off authorizing creation of `database/migrations/0005_vector_hnsw_index.sql`.

