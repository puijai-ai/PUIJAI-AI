# PUIJAI Embedding Benchmark Runner (`AI-02 Gemini 4 Carbon`)

Reproducible multi-provider Thai mental-health retrieval benchmark harness measuring:
- Dense-only vs. Hybrid Retrieval (`pythainlp` `newmm` + domain lexicon `search_tokens` + `pg_trgm` trigram + RRF $k=60$)
- `Recall@5`, `MRR@10`, graded `nDCG@10`
- Per-query Latency `P50 / P95 / P99` (ms) & Corpus Throughput
- Isolated Process Peak RAM (`psutil` RSS MB)
- Embedding Dimension & PostgreSQL `extensions.halfvec(D)` Storage Math
- Estimated Cost per 100k queries (when verified public pricing applies)

## Supported Providers
1. `bge_m3_onnx_int8` — `Xenova/bge-m3` (`onnx/model_int8.onnx` split to external mmap `.onnx_data`, `1024d`, local CPU, `batch_size=1`)
2. `bge_m3_fp32` — `BAAI/bge-m3` (`onnx/model.onnx` + `onnx/model.onnx_data` external mmap, `1024d`, local CPU, `batch_size=1`)
3. `gemini_embedding_1536d` / `gemini_embedding_3072d` — Google `gemini-embedding-001` (requires `GEMINI_API_KEY` or `GOOGLE_API_KEY` in env)
4. `openai_text_embedding_3_large_1536d` — OpenAI `text-embedding-3-large` (requires `OPENAI_API_KEY` in env)
5. `cohere_embed_v4_1536d` — Cohere `embed-v4.0` (requires `COHERE_API_KEY` in env)

## Safe Execution (Zero Secret Leakage, Cache Kept on Drive E:)
Pre-stage `BAAI/bge-m3` FP32 weights via resumable 8 MiB checkpoints onto Drive `E:`:
```powershell
python scripts/embedding_benchmark/download_fp32_weights.py
```

Run a single provider in an isolated worker process:
```powershell
python scripts/embedding_benchmark/run_single_provider.py --provider bge_m3_onnx_int8
python scripts/embedding_benchmark/run_single_provider.py --provider bge_m3_fp32
```

Run all providers sequentially (or aggregate existing per-provider JSON files):
```powershell
python scripts/embedding_benchmark/run_all.py
python scripts/embedding_benchmark/run_all.py --aggregate-only
```

Raw outputs are written to `data/embedding_benchmark/results/<provider>.json` and `data/embedding_benchmark/results/benchmark_summary.json`.

