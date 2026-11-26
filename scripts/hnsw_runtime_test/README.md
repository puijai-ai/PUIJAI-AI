# PUIJAI — PostgreSQL 17 + `pgvector` `halfvec(1024)` HNSW Runtime Test Harness

- **Owner:** `AI-02 Gemini 4 Carbon`
- **Scope:** Isolated non-production runtime verification of PostgreSQL `17` + `pgvector >= 0.7.0` + `extensions.halfvec(1024)` + `extensions.halfvec_cosine_ops` HNSW index (`10,000` synthetic records, Exact vs. HNSW ANN `Recall@5`/`Recall@10`, `P50`/`P95` SQL latency, `pg_relation_size`, and `EXPLAIN (ANALYZE, BUFFERS)`).
- **Strict Production Lock:** Refuses to connect to any non-localhost URL by default and **never** creates or deploys `database/migrations/0005_vector_hnsw_index.sql`.

## Files
- `env_preflight.py` — Read-only host check (PostgreSQL/Docker binaries, `C:`/`D:`/`E:` disk headroom, physical & virtual commit RAM, WSL VHDX paths, and `TEST_DATABASE_URL` safety gate).
- `sql/01_isolated_hnsw_setup_and_verify.sql` — Reproducible end-to-end SQL suite seeding `10,000` deterministic synthetic `halfvec(1024)` rows (`setseed(0.20261126)`, zero PII) and running `EXPLAIN (ANALYZE, BUFFERS)` + Exact-vs-HNSW benchmark.
- `run_hnsw_runtime_benchmark.py` — Orchestrator writing structured evidence to `logs/env_preflight_probe.json`, `logs/hnsw_runtime_run.json`, and `logs/raw_sql_and_explain.log`.

## Execution

### 1. Run Read-Only Environment Preflight
```powershell
python scripts/hnsw_runtime_test/env_preflight.py
```

### 2. Run Full Live Benchmark (Once Isolated Postgres 17 on Drive `E:` Is Provisioned)
```powershell
$env:TEST_DATABASE_URL = "postgresql://postgres:postgres@127.0.0.1:54332/puijai_hnsw_test"
python scripts/hnsw_runtime_test/run_hnsw_runtime_benchmark.py
```
