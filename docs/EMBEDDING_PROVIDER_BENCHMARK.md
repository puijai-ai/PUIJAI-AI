# PUIJAI — Embedding Provider, Model ID & Vector Dimension Technical Benchmark

> **Document Status:** `DRAFT — PHASE 1 ARCHITECTURE RESEARCH (AI-02 Gemini 4 Carbon), PENDING PM REVIEW & USER SELECTION`  
> **Governance Lock:** **ZERO HNSW Index (`0005_vector_hnsw_index.sql`) has been created.** No Embedding Provider or Vector Dimension will be committed to SQL or `.env.example` until the user explicitly approves one option below.

---

## 1. Verified Technical Specifications (From Official Provider Documentation)

All specifications below were verified against official documentation and `pgvector` specifications on `2026-11-26`:

| Candidate Provider | Official Model ID | Native Dimension | Configurable (Matryoshka) Dimensions | Max Input Tokens | Thai / Multilingual Support | `pgvector` `halfvec` HNSW Fit (`<= 4,000` dims) | Data Residency / PDPA §26 Posture |
| :--- | :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **Option 1: Google Gemini API** | `gemini-embedding-001` | `3,072` | `128`–`3,072` via `output_dimensionality` *(Google recommends `3,072`, `1,536`, or `768`; **requires manual L2 normalization when `< 3,072`**)* | `2,048` *(text-only)* | 100+ languages incl. Thai; top-tier MTEB Multilingual standing | **Fits** (`halfvec(3072)` or `halfvec(1536)`) | External API call — requires Stage-1 PII redaction + zero-data-retention tier verification |
| **Option 2: OpenAI API** | `text-embedding-3-large` / `text-embedding-3-small` | `3,072` / `1,536` | Flexible via `dimensions` parameter (e.g., `1,024`, `1,536`) | `8,192` (`8,191` safe) | Multilingual incl. Thai; `large` stronger on non-English than `small` | **Fits** (`halfvec(3072)` or `halfvec(1536)`) | External API call — requires Stage-1 PII redaction; API pricing `\$0.13` / `\$0.02` per 1M input tokens |
| **Option 3: Cohere API** | `embed-v4.0` *(successor to `embed-multilingual-v3.0` 1,024d / 512 tokens)* | `1,536` | `256`, `512`, `1,024`, `1,536` | `128,000` *(multimodal text+image)* | 100+ languages incl. Thai (explicit multilingual optimization) | **Fits** (`halfvec(1536)` or `halfvec(1024)`) | External API call — requires Stage-1 PII redaction + commercial API contract check |
| **Option 4: Self-Hosted Open-Source** | `BAAI/bge-m3` | `1,024` *(dense)* | Fixed `1,024` dense *(also outputs lexical sparse + multi-vector)* | `8,192` | 100+ languages incl. strong Thai retrieval & cross-lingual alignment | **Fits** (`halfvec(1024)` — also under standard `vector` `2,000` limit) | **Strongest PDPA §26 posture:** runs inside PUIJAI VPC/container with **zero third-party text transfer** |

---

## 2. Verified `pgvector` HNSW Index Constraints
- Standard 32-bit `vector` HNSW/IVFFlat index limit: **maximum `2,000` dimensions** (cannot index native `3,072`-dim vectors without truncation).
- 16-bit **`extensions.halfvec`** HNSW index limit (`pgvector >= 0.7.0`): **maximum `4,000` dimensions** while reducing index RAM/storage by ~50% with negligible recall loss.
- Because `0001_init_core.sql` already uses `embedding extensions.halfvec` with `embedding_dimensions`, **every option above (`1,024`, `1,536`, or `3,072`) is natively indexable via `halfvec_cosine_ops`** once approved.

---

## 3. Comparative Pros, Cons & Trade-Offs for PUIJAI

| Option | Key Advantages | Key Risks / Trade-Offs |
| :--- | :--- | :--- |
| **Option 1: `gemini-embedding-001` (`1,536` or `3,072` dims)** | Strongest multilingual MTEB standing for Thai; aligns naturally if team already holds Google AI / Vertex credentials; `3,072` fits `halfvec` natively without manual renormalization | `2,048` token cap (adequate for `400–600` token RAG chunks, tighter for long transcripts); if truncated to `1,536`/`768`, developer MUST L2-normalize vectors; outbound API call requires strict PII redaction |
| **Option 2: `text-embedding-3-large` (`1,536` or `3,072` dims)** | Low cost (`\$0.13`/1M tokens for `large`, `\$0.02`/1M for `small`), `8,192` token window, mature SDKs | Thai nuance retrieval on `small` trails dedicated multilingual models (`bge-m3`, `gemini-embedding-001`, `embed-v4.0`); outbound API call requires strict PII redaction |
| **Option 3: `embed-v4.0` (`1,536` dims)** | Massive `128k` token window, multimodal PDF/image embedding capability, strong Thai multilingual quality | Additional third-party vendor/API key to manage and pay for alongside primary LLM |
| **Option 4: `BAAI/bge-m3` (`1,024` dims, Self-Hosted)** | **Zero third-party API transfer of sensitive Thai mental-health text** (gold standard for PDPA §26), `8,192` tokens, zero per-token API fees, `1,024d` gives compact/fast HNSW index | Requires ~2.5–4 GB RAM (CPU inference ~80–250ms/query or small GPU) inside `ai-engine/` deployment container |

---

## 4. Architectural Recommendations for User Decision (`AI-02`)

1. **Recommendation A (Best PDPA Sovereignty + Zero Extra API Key — If `ai-engine` can allocate `>= 4 GB RAM`):**  
   Select **`BAAI/bge-m3` (`1,024` dims, `extensions.halfvec(1024)`)** self-hosted inside `ai-engine/`. Sensitive Thai mental-health user messages never leave PUIJAI's server boundary during RAG retrieval.
2. **Recommendation B (Zero Inference Infrastructure Overhead — Managed API):**  
   Select **`gemini-embedding-001` (`3,072` dims native `halfvec(3072)` to avoid truncation renormalization bugs, OR `1,536` dims with unit-tested L2 normalization)** — strictly paired with Stage-1 PII redaction and verified non-training API terms.

> **Action Required Before Creating `0005_vector_hnsw_index.sql`:**  
> User must explicitly approve `(1) Provider`, `(2) Model ID`, and `(3) Target Dimension` (plus confirm available API key or container RAM budget). Until approved, `0005_vector_hnsw_index.sql` remains **NOT CREATED**.

