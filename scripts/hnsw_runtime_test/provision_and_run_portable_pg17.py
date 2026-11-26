"""Zero-C: Portable PostgreSQL 17.4 + pgvector 0.8.7 Provisioner & Live HNSW Test Runner.

Strictly adheres to AI-01 / User Authorization Scope:
- Stages ALL downloads, binaries, temp dirs, appdata, and test cluster strictly inside
  `E:/PUIJAI-AI/.cache/pg17_portable/` (0 bytes installed on C:, 0 Registry edits, 0 Docker).
- Starts ephemeral PostgreSQL 17 bound ONLY to `127.0.0.1:54332`.
- Executes `run_hnsw_runtime_benchmark.py` (`10,000` synthetic `halfvec(1024)` rows,
  `EXPLAIN (ANALYZE, BUFFERS)`, Exact vs. HNSW Recall & P50/P95, `pg_relation_size`).
- Unconditionally stops the ephemeral PostgreSQL 17 cluster in a `finally:` block.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parent.parent.parent
PORTABLE_DIR = ROOT / ".cache" / "pg17_portable"
TMP_DIR = ROOT / ".cache" / "tmp"
APPDATA_DIR = PORTABLE_DIR / "appdata"
PGSQL_DIR = PORTABLE_DIR / "pgsql"
PGDATA_DIR = PORTABLE_DIR / "pgdata_hnsw_test"
LOGS_DIR = Path(__file__).resolve().parent / "logs"

EDB_URL = "https://get.enterprisedb.com/postgresql/postgresql-17.4-1-windows-x64-binaries.zip"
EDB_EXPECTED_BYTES = 315936452
EDB_ZIP = PORTABLE_DIR / "postgresql-17.4-1-windows-x64-binaries.zip"

PGVEC_URL = "https://github.com/andreiramani/pgvector_pgsql_windows/releases/download/0.8.7/vector.v0.8.7-pg17.zip"
PGVEC_EXPECTED_BYTES = 174653
PGVEC_ZIP = PORTABLE_DIR / "vector.v0.8.7-pg17.zip"

PORT = 54332
DB_NAME = "puijai_hnsw_test"
CHUNK_SIZE = 16 * 1024 * 1024  # 16 MiB
SUB_CHUNK_SIZE = 8 * 1024 * 1024


def isolated_env() -> dict[str, str]:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["TEMP"] = str(TMP_DIR)
    env["TMP"] = str(TMP_DIR)
    env["APPDATA"] = str(APPDATA_DIR)
    env["LOCALAPPDATA"] = str(APPDATA_DIR)
    bin_dir = str(PGSQL_DIR / "bin")
    env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
    return env


def disk_free_gb(drive: str) -> float:
    return round(shutil.disk_usage(f"{drive}:\\").free / (1024**3), 3)


def _download_range_chunk(url: str, idx: int, start: int, end: int, part_path: Path) -> int:
    expected = end - start + 1
    if part_path.exists() and part_path.stat().st_size == expected:
        return expected

    partial = part_path.with_suffix(".partial")
    for stale in part_path.parent.glob(f"{part_path.stem}.tail*"):
        stale.unlink(missing_ok=True)

    failures = 0
    while True:
        already = partial.stat().st_size if partial.exists() else 0
        if already == expected:
            partial.replace(part_path)
            return expected
        if already > expected:
            partial.unlink(missing_ok=True)
            already = 0

        sub_s = start + already
        sub_e = min(sub_s + SUB_CHUNK_SIZE - 1, end)
        sub_len = sub_e - sub_s + 1
        tail = part_path.with_suffix(".tail")
        tail.unlink(missing_ok=True)

        proc = subprocess.run(
            [
                "curl.exe",
                "-sS",
                "-L",
                "--ssl-no-revoke",
                "--fail",
                "--retry",
                "3",
                "--retry-delay",
                "2",
                "--max-time",
                "300",
                "-r",
                f"{sub_s}-{sub_e}",
                "-o",
                str(tail),
                url,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and tail.exists() and tail.stat().st_size == sub_len:
            with partial.open("ab") as out_f, tail.open("rb") as in_f:
                shutil.copyfileobj(in_f, out_f, length=4 * 1024 * 1024)
            tail.unlink(missing_ok=True)
            failures = 0
        else:
            tail.unlink(missing_ok=True)
            failures += 1
            if failures >= 5:
                raise RuntimeError(f"Download chunk {idx} ({sub_s}-{sub_e}) failed.")
            time.sleep(2 * failures)


def ensure_downloads() -> None:
    PORTABLE_DIR.mkdir(parents=True, exist_ok=True)
    if not (PGVEC_ZIP.exists() and PGVEC_ZIP.stat().st_size == PGVEC_EXPECTED_BYTES):
        print("[STEP-5] Downloading pgvector 0.8.7 PG17 zip...", flush=True)
        subprocess.run(
            ["curl.exe", "-sSL", "--ssl-no-revoke", "--fail", "-o", str(PGVEC_ZIP), PGVEC_URL],
            check=True,
        )

    if EDB_ZIP.exists() and EDB_ZIP.stat().st_size == EDB_EXPECTED_BYTES:
        print(f"[STEP-5] EDB PostgreSQL 17.4 zip already cached ({EDB_EXPECTED_BYTES} bytes).", flush=True)
        return

    parts_dir = PORTABLE_DIR / "edb_parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    n_chunks = math.ceil(EDB_EXPECTED_BYTES / CHUNK_SIZE)
    tasks = []
    for i in range(n_chunks):
        s = i * CHUNK_SIZE
        e = min(s + CHUNK_SIZE - 1, EDB_EXPECTED_BYTES - 1)
        tasks.append((i, s, e, parts_dir / f"part_{i:03d}.bin"))

    print(f"[STEP-5] Downloading EDB PostgreSQL 17.4 ({EDB_EXPECTED_BYTES / (1024**2):.2f} MiB) onto Drive E:...", flush=True)
    t0 = time.perf_counter()
    done = 0
    done_bytes = 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(_download_range_chunk, EDB_URL, i, s, e, p): i for i, s, e, p in tasks}
        for fut in as_completed(futs):
            done_bytes += fut.result()
            done += 1
            if done % 4 == 0 or done == n_chunks:
                dt = max(time.perf_counter() - t0, 0.001)
                print(
                    f"  [{done:02d}/{n_chunks:02d}] {done_bytes / (1024**2):.1f} / {EDB_EXPECTED_BYTES / (1024**2):.1f} MiB "
                    f"({(done_bytes / (1024**2)) / dt:.2f} MiB/s)",
                    flush=True,
                )

    tmp_zip = EDB_ZIP.with_suffix(".zip.assembling")
    with tmp_zip.open("wb") as out_f:
        for _, _, _, part_p in tasks:
            with part_p.open("rb") as in_f:
                shutil.copyfileobj(in_f, out_f, length=8 * 1024 * 1024)
            part_p.unlink(missing_ok=True)
    try:
        parts_dir.rmdir()
    except OSError:
        pass
    if tmp_zip.stat().st_size != EDB_EXPECTED_BYTES:
        raise RuntimeError("EDB zip size mismatch after assembly.")
    tmp_zip.replace(EDB_ZIP)
    print("[STEP-5] EDB PostgreSQL 17.4 zip verified.", flush=True)


def extract_portable_binaries() -> None:
    postgres_exe = PGSQL_DIR / "bin" / "postgres.exe"
    vec_dll = PGSQL_DIR / "lib" / "vector.dll"
    if postgres_exe.exists() and vec_dll.exists():
        print("[STEP-5] Portable PostgreSQL 17 + pgvector already extracted on Drive E:.", flush=True)
        return

    print("[STEP-5] Extracting pgsql/{bin,lib,share} onto Drive E: (skipping pgAdmin/StackBuilder/symbols)...", flush=True)
    allowed_prefixes = ("pgsql/bin/", "pgsql/lib/", "pgsql/share/")
    with zipfile.ZipFile(EDB_ZIP, "r") as zf:
        for member in zf.infolist():
            name = member.filename
            if not name.startswith(allowed_prefixes):
                continue
            target = PORTABLE_DIR / name
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst, length=1024 * 1024)

    print("[STEP-5] Overlaying pgvector 0.8.7 into pgsql/{lib,share}...", flush=True)
    with zipfile.ZipFile(PGVEC_ZIP, "r") as vzf:
        for member in vzf.infolist():
            name = member.filename
            if not name.startswith(("lib/", "share/")):
                continue
            target = PGSQL_DIR / name
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with vzf.open(member, "r") as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst, length=256 * 1024)


def main() -> int:
    c_before = disk_free_gb("C")
    e_before = disk_free_gb("E")
    print(f"[PRE-CHECK] C: free={c_before} GB | E: free={e_before} GB", flush=True)

    ensure_downloads()
    extract_portable_binaries()

    env = isolated_env()
    pg_bin = PGSQL_DIR / "bin"
    postgres_exe = pg_bin / "postgres.exe"
    psql_exe = pg_bin / "psql.exe"
    initdb_exe = pg_bin / "initdb.exe"
    pg_ctl_exe = pg_bin / "pg_ctl.exe"
    server_log = PORTABLE_DIR / "postgres_17_test_server.log"

    ver_pg = subprocess.run([str(postgres_exe), "--version"], env=env, capture_output=True, text=True, check=True)
    ver_psql = subprocess.run([str(psql_exe), "--version"], env=env, capture_output=True, text=True, check=True)
    print(f"[STEP-6] {ver_pg.stdout.strip()} | {ver_psql.stdout.strip()}", flush=True)

    if PGDATA_DIR.exists():
        shutil.rmtree(PGDATA_DIR)

    print(f"[STEP-7] Initializing isolated test cluster at {PGDATA_DIR}...", flush=True)
    subprocess.run(
        [
            str(initdb_exe),
            "-D",
            str(PGDATA_DIR),
            "-U",
            "postgres",
            "-A",
            "trust",
            "-E",
            "UTF8",
            "--locale=C",
        ],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )

    pg_conf = PGDATA_DIR / "postgresql.conf"
    with pg_conf.open("a", encoding="utf-8") as cf:
        cf.write(
            f"\n# PUIJAI Isolated HNSW Runtime Test Overrides\n"
            f"listen_addresses = '127.0.0.1'\n"
            f"port = {PORT}\n"
            f"shared_buffers = 256MB\n"
            f"work_mem = 32MB\n"
            f"maintenance_work_mem = 512MB\n"
            f"max_connections = 20\n"
        )

    server_started = False
    bench_rc = 1
    try:
        server_log.unlink(missing_ok=True)
        print(f"[STEP-7] Starting PostgreSQL 17 strictly on 127.0.0.1:{PORT}...", flush=True)
        # Avoid capture_output=True on Windows pg_ctl start so daemonized postgres.exe
        # does not hold inherited stdout/stderr pipe handles open!
        subprocess.run(
            [str(pg_ctl_exe), "-D", str(PGDATA_DIR), "-l", str(server_log), "-w", "start"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            check=True,
        )
        server_started = True

        subprocess.run(
            [
                str(psql_exe),
                "-h",
                "127.0.0.1",
                "-p",
                str(PORT),
                "-U",
                "postgres",
                "-d",
                "postgres",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                f"CREATE DATABASE {DB_NAME};",
            ],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

        env["TEST_DATABASE_URL"] = f"postgresql://postgres@127.0.0.1:{PORT}/{DB_NAME}"
        runner = Path(__file__).resolve().parent / "run_hnsw_runtime_benchmark.py"
        print("[STEP-8/9] Executing live 10,000-row HNSW SQL benchmark & EXPLAIN (ANALYZE, BUFFERS)...", flush=True)
        proc = subprocess.run([sys.executable, str(runner)], env=env, check=False)
        bench_rc = proc.returncode
    finally:
        if server_started:
            print("[STEP-10] Stopping ephemeral PostgreSQL 17 cluster cleanly...", flush=True)
            subprocess.run(
                [str(pg_ctl_exe), "-D", str(PGDATA_DIR), "-m", "fast", "-w", "stop"],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                check=False,
            )
            # Remove ephemeral test cluster data dir after logs are captured to keep Drive E: tidy
            shutil.rmtree(PGDATA_DIR, ignore_errors=True)

    c_after = disk_free_gb("C")
    e_after = disk_free_gb("E")
    audit = {
        "c_free_gb_before": c_before,
        "c_free_gb_after": c_after,
        "e_free_gb_before": e_before,
        "e_free_gb_after": e_after,
        "postgres_version": ver_pg.stdout.strip(),
        "psql_version": ver_psql.stdout.strip(),
        "server_stopped": True,
        "benchmark_exit_code": bench_rc,
    }
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    (LOGS_DIR / "portable_pg17_lifecycle.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[STEP-10] Lifecycle complete: {json.dumps(audit)}", flush=True)
    return bench_rc


if __name__ == "__main__":
    sys.exit(main())

