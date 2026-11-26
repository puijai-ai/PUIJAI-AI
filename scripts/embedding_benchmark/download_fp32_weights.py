"""Resumable, low-RAM Range downloader for BAAI/bge-m3 FP32 ONNX weights on Drive E:.

Downloads `onnx/sentencepiece.bpe.model`, `onnx/model.onnx`, and the 2.27 GB
`onnx/model.onnx_data` into `E:/PUIJAI-AI/.cache/models/BAAI--bge-m3/onnx/`
using 64 MiB byte-range chunks via native `curl.exe` (< 25 MB Python RSS, 0 bytes on C:),
so `run_single_provider.py --provider bge_m3_fp32` measures true local model load latency.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import math
import os
from pathlib import Path
import subprocess
import sys
import time

from providers import MODELS_CACHE, TMP_CACHE, stream_hf_file

os.environ["TEMP"] = str(TMP_CACHE)
os.environ["TMP"] = str(TMP_CACHE)

REPO_ID = "BAAI/bge-m3"
REL_DATA = "onnx/model.onnx_data"
EXPECTED_SIZE = 2266820608
CHUNK_SIZE = 64 * 1024 * 1024  # 64 MiB
MAX_WORKERS = 6


SUB_CHUNK_SIZE = 8 * 1024 * 1024  # 8 MiB atomic resume step (~35s per step)


def download_chunk(url: str, idx: int, start: int, end: int, part_path: Path) -> int:
    expected_len = end - start + 1
    if part_path.exists() and part_path.stat().st_size == expected_len:
        return expected_len

    partial_path = part_path.with_suffix(".partial")
    for stale in part_path.parent.glob(f"{part_path.stem}.tail*"):
        stale.unlink(missing_ok=True)

    old_attempt = part_path.with_suffix(".attempt1")
    if not partial_path.exists() and old_attempt.exists():
        if 0 < old_attempt.stat().st_size <= expected_len:
            old_attempt.replace(partial_path)
        else:
            old_attempt.unlink(missing_ok=True)

    hf_token = os.environ.get("HF_TOKEN")
    failures = 0
    while True:
        already = partial_path.stat().st_size if partial_path.exists() else 0
        if already == expected_len:
            partial_path.replace(part_path)
            return expected_len
        if already > expected_len:
            partial_path.unlink(missing_ok=True)
            already = 0

        sub_start = start + already
        sub_end = min(sub_start + SUB_CHUNK_SIZE - 1, end)
        sub_expected = sub_end - sub_start + 1
        tail_tmp = part_path.with_suffix(".tail")
        tail_tmp.unlink(missing_ok=True)

        cmd = [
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
            f"{sub_start}-{sub_end}",
            "-o",
            str(tail_tmp),
        ]
        if hf_token:
            cmd.extend(["-H", f"Authorization: Bearer {hf_token}"])
        cmd.append(url)

        proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
        if proc.returncode == 0 and tail_tmp.exists() and tail_tmp.stat().st_size == sub_expected:
            with partial_path.open("ab") as out_f, tail_tmp.open("rb") as in_f:
                while True:
                    buf = in_f.read(4 * 1024 * 1024)
                    if not buf:
                        break
                    out_f.write(buf)
            tail_tmp.unlink(missing_ok=True)
            failures = 0
        else:
            tail_tmp.unlink(missing_ok=True)
            failures += 1
            if failures >= 6:
                raise RuntimeError(
                    f"Chunk {idx} sub-range ({sub_start}-{sub_end}) failed after 6 attempts."
                )
            time.sleep(2 * failures)


def ensure_fp32_artifacts() -> Path:
    print("[FP32-PREP] Ensuring sentencepiece.bpe.model and model.onnx...", flush=True)
    stream_hf_file(REPO_ID, "onnx/sentencepiece.bpe.model")
    stream_hf_file(REPO_ID, "onnx/model.onnx")

    dest = MODELS_CACHE / REPO_ID.replace("/", "--") / REL_DATA
    if dest.exists() and dest.stat().st_size == EXPECTED_SIZE:
        print(f"[FP32-PREP] {dest} already complete ({EXPECTED_SIZE} bytes).", flush=True)
        return dest

    parts_dir = dest.parent / "onnx_data_parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/{REPO_ID}/resolve/main/{REL_DATA}"

    num_chunks = math.ceil(EXPECTED_SIZE / CHUNK_SIZE)
    tasks: list[tuple[int, int, int, Path]] = []
    for idx in range(num_chunks):
        start = idx * CHUNK_SIZE
        end = min(start + CHUNK_SIZE - 1, EXPECTED_SIZE - 1)
        tasks.append((idx, start, end, parts_dir / f"part_{idx:03d}.bin"))

    t0 = time.perf_counter()
    completed_bytes = 0
    done_chunks = 0
    print(
        f"[FP32-PREP] Downloading {REL_DATA} ({EXPECTED_SIZE / (1024**2):.1f} MiB) "
        f"in {num_chunks} chunks ({MAX_WORKERS} parallel curl workers) onto Drive E:...",
        flush=True,
    )

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        fut_map = {
            pool.submit(download_chunk, url, idx, s, e, p): idx
            for idx, s, e, p in tasks
        }
        for fut in as_completed(fut_map):
            nbytes = fut.result()
            completed_bytes += nbytes
            done_chunks += 1
            elapsed = max(time.perf_counter() - t0, 0.001)
            mb_done = completed_bytes / (1024**2)
            rate = mb_done / elapsed
            if done_chunks % 4 == 0 or done_chunks == num_chunks:
                print(
                    f"  [{done_chunks:02d}/{num_chunks:02d}] {mb_done:.1f} / {EXPECTED_SIZE / (1024**2):.1f} MiB "
                    f"({rate:.2f} MiB/s, elapsed {elapsed:.0f}s)",
                    flush=True,
                )

    print("[FP32-PREP] Assembling verified parts into model.onnx_data...", flush=True)
    assembled_tmp = dest.with_suffix(".onnx_data.assembling")
    with assembled_tmp.open("wb") as out_fh:
        for _, _, expected_end, part_path in tasks:
            with part_path.open("rb") as in_fh:
                while True:
                    block = in_fh.read(8 * 1024 * 1024)
                    if not block:
                        break
                    out_fh.write(block)
            part_path.unlink(missing_ok=True)

    try:
        parts_dir.rmdir()
    except OSError:
        pass

    actual = assembled_tmp.stat().st_size
    if actual != EXPECTED_SIZE:
        raise RuntimeError(f"Assembled size mismatch: got {actual}, expected {EXPECTED_SIZE}")
    assembled_tmp.replace(dest)
    print(f"[FP32-PREP] Ready: {dest} ({actual} bytes).", flush=True)
    return dest


if __name__ == "__main__":
    try:
        ensure_fp32_artifacts()
        sys.exit(0)
    except Exception as exc:  # noqa: BLE001
        print(f"[FP32-PREP-ERROR] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)

