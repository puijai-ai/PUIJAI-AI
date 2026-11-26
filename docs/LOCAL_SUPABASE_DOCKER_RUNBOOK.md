# PUIJAI — Path A Local Ephemeral Supabase (Docker Desktop) Pre-Install Assessment & Runbook

> **Document Status:** `DRAFT — PHASE 1 PRE-INSTALL IMPACT & RUNBOOK (AI-04 Gemini 4 Hydrogen & AI-05 Gemini 3.8 Flash), PENDING USER APPROVAL BEFORE ANY INSTALLATION`  
> **Safety Confirmation:** **ZERO software has been installed, ZERO OS settings have been modified, and ZERO migrations have been run against any Supabase Production or Cloud project.**

---

## 1. Verified Local Host Hardware & Readiness Audit (`AI-04`)

Collected via read-only Windows PowerShell inspection (`Get-CimInstance`, `Get-PSDrive`, `wsl --list -v`, `Get-NetTCPConnection`) on `2026-11-26`:

| Resource | Measured Value `[VERIFIED]` | Path A Requirement | Readiness Verdict |
| :--- | :--- | :--- | :---: |
| **CPU & Virtualization** | `AMD Ryzen 5 7535HS` (`6` Cores / `12` Logical), `VirtualizationFirmwareEnabled = True` | `>= 4` Cores + Hardware Virtualization | **READY** |
| **RAM (Physical)** | Total: **`15.31 GB`** \| Currently Free: **`3.54 GB`** | Local Supabase stack needs `~2.5–4.0 GB` RAM while running | **TIGHT — Needs `.wslconfig` cap (`4 GB`) & closing idle apps** |
| **Drive `C:` Free Space** | **`1.67 GB` FREE** (`229.52 GB` used) | Default Docker Desktop + WSL2 VHDX + Supabase images require **`12–15 GB`** | **CRITICAL BLOCKER ON `C:` — DO NOT INSTALL TO DEFAULT `C:` PATH!** |
| **Drive `E:` Free Space** | **`55.30 GB` FREE** (`1.39 GB` used) | `>= 15 GB` free | **READY (Use `E:\Docker` & `E:\DockerData`)** |
| **WSL 2 Status** | WSL 2 enabled; existing stopped distros detected: `podman-machine-default` (WSL 2, Stopped), `PCMClawUbuntu` (WSL 2, Stopped) | WSL 2 enabled | **READY (Check existing Podman / WSL usage first)** |
| **Supabase Local Ports** | `54321`, `54322`, `54323`, `54324`, `54329` = **ALL `FREE`** | Required localhost ports free | **READY** |
| **Node / `npx` / `winget`** | `Node v25.6.1`, `npm 11.9.0`, `npx`, `winget`, `choco` installed; `docker`/`psql`/`supabase` = `MISSING` | `npx supabase@latest` + container engine | **Needs Container Engine** |

---

## 2. Resource Requirements & System Impact Disclosure (MANDATORY BEFORE INSTALL)

Installing **Path A (Docker Desktop + Local Ephemeral Supabase)** will have the following concrete resource and OS impacts:

1. **Disk Space Impact (`~10–15 GB` total):**
   - Docker Desktop binaries: `~1.8 GB`
   - Supabase Local Docker images (`postgres:17`, `gotrue`, `postgrest`, `storage-api`, `kong`, `realtime`, `supavisor`, `studio`, `pg-meta`): `~6–8 GB`
   - Ephemeral database volume + build cache: `~2–4 GB`
   - **CRITICAL WARNING:** Because Drive **`C:` has only `1.67 GB` free**, running a default installer (`winget install Docker.DockerDesktop` without custom flags) **WILL EXHAUST DRIVE `C:` AND RISK WINDOWS INSTABILITY**. Installation **MUST** redirect both application and WSL 2 data root to **Drive `E:`** (`E:\Docker` and `E:\DockerData`) — OR the user must first free `>= 20 GB` on `C:`.
2. **RAM & CPU Impact:**
   - Running Supabase Local containers consumes **`~2.5–4.0 GB` RAM** inside the `vmmemWSL` VM.
   - Because current free RAM is **`3.54 GB`** (out of `15.31 GB`), creating `%USERPROFILE%\.wslconfig` capped at `memory=4GB` and `processors=4` is mandatory so Windows remains responsive.
   - **Do NOT run local `BAAI/bge-m3` FP32 (`~4 GB` RAM) concurrently with local Supabase containers** on this `15.31 GB` host (stop idle apps or use ONNX INT8 `~1 GB` RAM during combined benchmarks).
3. **OS / Reboot / Security Impact:**
   - Docker Desktop installation on Windows typically requires **Administrator (UAC) approval** and **1 Windows restart** (or sign-out/sign-in) to add the user to `docker-users`.
   - Binds strictly to `127.0.0.1` localhost ports (`54321–54329`) — zero exposure to external networks and **zero connection to any Supabase Production project**.
   - **Note on Existing `podman-machine-default`:** WSL already lists a stopped `podman-machine-default` distro; installing Docker Desktop alongside Podman Desktop is possible, but confirm whether the user wants Docker Desktop on `E:` or prefers freeing `C:` / checking Podman compatibility first.

---

## 3. Step-by-Step Installation & Synthetic Test Runbook (`AI-04` + `AI-05` — Execute ONLY After User Approval)

### Phase A: Safe Non-`C:` Installation (`AI-04` — Pending User "Go")
1. **Create WSL Memory Cap (`%USERPROFILE%\.wslconfig`)** to protect the `15.31 GB` host:
   ```ini
   [wsl2]
   memory=4GB
   processors=4
   swap=2GB
   ```
2. **Install Docker Desktop Targeting Drive `E:` (NOT `C:`):**
   Download official `Docker Desktop Installer.exe` to `E:\Downloads\` and run in elevated PowerShell:
   ```powershell
   & "E:\Downloads\Docker Desktop Installer.exe" install `
     --installation-dir="E:\Docker" `
     --wsl-default-data-root="E:\DockerData" `
     --windows-containers-default-data-root="E:\DockerWin"
   ```
3. **Restart Windows** (if prompted), start Docker Desktop, and verify:
   ```powershell
   docker --version
   docker info --format "{{.DockerRootDir}}"
   ```

### Phase B: Ephemeral Local Supabase Boot & Gate `G-04` Execution (`AI-05` — 100% Synthetic Data Only)
1. **Verify Zero Production Credentials Loaded:** Confirm no `.env` file with cloud/Production `SUPABASE_URL` or `DATABASE_POOLER_URL` is sourced in the shell.
2. **Start Isolated Local Supabase Stack (`--workdir database`):**
   ```powershell
   npx supabase@latest --workdir database start
   ```
3. **Reset & Apply Migrations `0001`–`0004` Cleanly (`T-DB-01`):**
   ```powershell
   npx supabase@latest --workdir database db reset
   ```
4. **Run `pgTAP` RLS & Storage Isolation Suite (`T-DB-03` — `22/22` Assertions):**
   ```powershell
   npx supabase@latest --workdir database test db
   ```
5. **Run Supabase Security & Schema Advisors (`T-DB-02`):**
   ```powershell
   npx supabase@latest --workdir database db advisors
   ```
6. **Run Synthetic Live Functional Checks (`T-DB-04` Thai Hybrid RAG, `T-DB-05` C-1 Two-Phase Export Cleanup + 5-Retry Audit Escalation, `T-DB-06` Profile Trigger + Pooler):**
   Execute inside an explicit `BEGIN; ... ROLLBACK;` test script using **100% synthetic Thai records** so zero test artifacts persist.
7. **Teardown After Capturing Evidence Logs:**
   ```powershell
   npx supabase@latest --workdir database stop --no-backup
   ```

