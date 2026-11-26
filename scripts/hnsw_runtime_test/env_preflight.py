"""Read-only Environment & Safety Preflight for PUIJAI PostgreSQL 17 HNSW Runtime Test.

Strictly read-only: NEVER installs Docker, NEVER modifies OS settings, and
UNCONDITIONALLY BLOCKS any connection string that is not an isolated localhost
test database (unless explicitly overridden with --allow-isolated-remote-test
on a `_test_isolated` database name).
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import psutil

ROOT = Path(__file__).resolve().parent.parent.parent
LOGS_DIR = Path(__file__).resolve().parent / "logs"

MIN_C_DRIVE_FOR_WSL_DOCKER_GB = 12.0
MIN_E_DRIVE_FOR_TEST_DB_GB = 4.0
MIN_FREE_RAM_MB = 1024.0


def _disk_free_gb(drive: str) -> dict[str, float] | None:
    p = Path(f"{drive}:\\")
    if not p.exists():
        return None
    usage = shutil.disk_usage(p)
    return {
        "total_gb": round(usage.total / (1024**3), 2),
        "used_gb": round(usage.used / (1024**3), 2),
        "free_gb": round(usage.free / (1024**3), 2),
    }


def _windows_commit_memory_mb() -> dict[str, float]:
    vm = psutil.virtual_memory()
    info = {
        "total_phys_gb": round(vm.total / (1024**3), 2),
        "available_phys_mb": round(vm.available / (1024**2), 1),
    }
    if os.name == "nt":
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                "$o=Get-CimInstance Win32_OperatingSystem; "
                "Write-Output (($o.TotalVirtualMemorySize/1024).ToString('F1') + ',' + ($o.FreeVirtualMemory/1024).ToString('F1'))",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and "," in proc.stdout.strip():
            tot_v, free_v = proc.stdout.strip().splitlines()[-1].split(",", 1)
            info["total_commit_mb"] = float(tot_v)
            info["free_commit_mb"] = float(free_v)
    return info


def _probe_wsl_distros_on_c_drive() -> list[dict[str, str]]:
    if os.name != "nt":
        return []
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            "Get-ChildItem 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Lxss' -ErrorAction SilentlyContinue | "
            "Get-ItemProperty | ForEach-Object { Write-Output ($_.DistributionName + '|' + $_.BasePath) }",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    rows: list[dict[str, str]] = []
    if proc.returncode == 0:
        for line in proc.stdout.splitlines():
            if "|" in line:
                name, base_path = line.strip().split("|", 1)
                rows.append(
                    {
                        "distro": name,
                        "base_path": base_path,
                        "on_c_drive": str(base_path.upper().startswith("C:")),
                    }
                )
    return rows


def validate_test_db_url_safety(db_url: str | None, allow_remote_isolated: bool = False) -> tuple[bool, str]:
    """Ensure we NEVER connect to a Production or unverified remote database."""
    if not db_url:
        return False, "TEST_DATABASE_URL is NOT_SET."
    parsed = urlparse(db_url)
    if parsed.scheme not in ("postgresql", "postgres"):
        return False, f"Invalid PostgreSQL scheme `{parsed.scheme}`."
    host = (parsed.hostname or "").lower()
    dbname = (parsed.path or "").lstrip("/")
    if host in ("127.0.0.1", "localhost", "::1"):
        if "prod" in dbname.lower():
            return False, f"Refusing database name `{dbname}` containing 'prod'."
        return True, f"Safe localhost isolated target ({host}/{dbname})."
    if allow_remote_isolated and dbname.endswith("_test_isolated") and "prod" not in host:
        return True, f"Explicitly authorized isolated remote test DB ({host}/{dbname})."
    return (
        False,
        f"PRODUCTION SAFETY BLOCK: Host `{host}` is not localhost (`127.0.0.1`/`localhost`). "
        "Remote/Production connections are strictly prohibited.",
    )


def run_preflight(allow_remote_isolated: bool = False) -> dict:
    binaries = {}
    for cmd in ("postgres", "psql", "pg_ctl", "initdb", "pg_config", "docker", "podman", "supabase", "wsl"):
        binaries[cmd] = shutil.which(cmd) or "MISSING"

    py_drivers = {}
    for mod in ("psycopg", "psycopg2", "asyncpg", "pgvector"):
        try:
            m = __import__(mod)
            py_drivers[mod] = getattr(m, "__version__", "INSTALLED")
        except ImportError:
            py_drivers[mod] = "MISSING"

    disks = {d: info for d in ("C", "D", "E") if (info := _disk_free_gb(d)) is not None}
    mem = _windows_commit_memory_mb()
    wsl_distros = _probe_wsl_distros_on_c_drive()

    test_db_url = os.environ.get("TEST_DATABASE_URL")
    url_safe, url_reason = validate_test_db_url_safety(test_db_url, allow_remote_isolated=allow_remote_isolated)

    blockers: list[str] = []
    if binaries["psql"] == "MISSING" and all(v == "MISSING" for k, v in py_drivers.items() if k != "pgvector"):
        blockers.append(
            "PostgreSQL client/server (`psql`, `postgres`, `initdb`) and Python drivers (`psycopg`, `psycopg2`, `asyncpg`) are all MISSING."
        )
    if binaries["postgres"] == "MISSING" and binaries["docker"] == "MISSING" and binaries["podman"] == "MISSING" and not test_db_url:
        blockers.append(
            "No local PostgreSQL 17 engine (`postgres`) and no container engine (`docker`, `podman`) available on host."
        )
    c_free = disks.get("C", {}).get("free_gb", 0.0)
    if c_free < MIN_C_DRIVE_FOR_WSL_DOCKER_GB and binaries["postgres"] == "MISSING" and not test_db_url:
        blockers.append(
            f"CRITICAL DISK CONSTRAINT ON DRIVE C:: Only {c_free:.2f} GB free (< {MIN_C_DRIVE_FOR_WSL_DOCKER_GB:.0f} GB safe threshold "
            "for default Docker Desktop / C:-backed WSL 2 VHDX expansion). Existing WSL distros reside on C:."
        )
    e_free = disks.get("E", {}).get("free_gb", 0.0)
    if e_free < MIN_E_DRIVE_FOR_TEST_DB_GB:
        blockers.append(f"Drive E: free space ({e_free:.2f} GB) is below {MIN_E_DRIVE_FOR_TEST_DB_GB:.1f} GB.")
    if mem["available_phys_mb"] < MIN_FREE_RAM_MB:
        blockers.append(f"Available physical RAM ({mem['available_phys_mb']:.1f} MB) is below {MIN_FREE_RAM_MB:.0f} MB.")
    if test_db_url and not url_safe:
        blockers.append(url_reason)

    ready = len(blockers) == 0 and (url_safe or binaries["postgres"] != "MISSING")

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "host": {
            "os": platform.platform(),
            "python": platform.python_version(),
            "cpu_logical_cores": psutil.cpu_count(logical=True),
        },
        "memory": mem,
        "disks": disks,
        "cli_binaries": binaries,
        "python_db_drivers": py_drivers,
        "wsl_distros": wsl_distros,
        "test_database_url_configured": bool(test_db_url),
        "test_database_url_safety": {"safe": url_safe, "detail": url_reason},
        "ready_for_live_postgres": ready,
        "status": "READY" if ready else "BLOCKED",
        "blockers": blockers,
    }

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    (LOGS_DIR / "env_preflight_probe.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [
        f"=== PUIJAI HNSW RUNTIME ENVIRONMENT PREFLIGHT ({report['timestamp_utc']}) ===",
        f"OVERALL PREFLIGHT STATUS : {report['status']}",
        f"OS / Python              : {report['host']['os']} | Python {report['host']['python']} | {report['host']['cpu_logical_cores']} logical cores",
        f"Memory                   : Total={mem['total_phys_gb']} GB | AvailPhys={mem['available_phys_mb']} MB | FreeCommit={mem.get('free_commit_mb', 'N/A')} MB",
        "Disks                    : " + " | ".join(f"{k}: {v['free_gb']} GB free ({v['used_gb']} GB used)" for k, v in disks.items()),
        "CLI Binaries             : " + ", ".join(f"{k}={v}" for k, v in binaries.items()),
        "Python DB Drivers        : " + ", ".join(f"{k}={v}" for k, v in py_drivers.items()),
        "WSL Distros              : " + (", ".join(f"{d['distro']}@{d['base_path']}" for d in wsl_distros) or "NONE"),
        f"TEST_DATABASE_URL Safety : {url_reason}",
    ]
    if blockers:
        lines.append("BLOCKERS DETECTED:")
        for idx, blk in enumerate(blockers, start=1):
            lines.append(f"  [{idx}] {blk}")
    (LOGS_DIR / "env_preflight_probe.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = run_preflight()
    print((LOGS_DIR / "env_preflight_probe.log").read_text(encoding="utf-8"))
    sys.exit(0 if rep["ready_for_live_postgres"] else 2)

