# Hotpath Rust Port Team

Seven [OpenBot](https://github.com/nightly-labs/openbot) agents profile Python workloads, audit FFI boundaries, implement safe Rust `cdylib` kernels, verify differential parity, benchmark FFI overhead, and package reversible dual-path cutovers.

Rewriting an entire service into Rust often fails on hidden host dependencies or subtle edge-case drift. Functions that hold stateful handles such as `sqlite3.Connection` cannot cleanly leave the host runtime ([fast-anything#200](https://github.com/EL4CTEO/fast-anything/issues/200)), kernels that accept `extern "C" fn` callbacks still bounce back into the host interpreter ([fast-anything#201](https://github.com/EL4CTEO/fast-anything/issues/201)), and fast ports can pass typical records while diverging on `NaN`, `inf`, negative numbers, or malformed input ([rust-anything#1883](https://github.com/erkamyaman/rust-anything/issues/1883)). Inspired by [rust-anything](https://github.com/erkamyaman/rust-anything) and [fast-anything](https://github.com/EL4CTEO/fast-anything), this team isolates only verified pure CPU hotpaths behind strict **GO** / **HOLD** gates and ships a dual-path fallback shim.

## Try the pilot

Run the offline Python + Rust C-ABI pilot in [examples/pilot/README.md](examples/pilot/README.md) with Python 3.10+ and Cargo:

```sh
python3 examples/pilot/run.py --output pilot-report.json
```

The pilot compiles `examples/pilot/rust_kernels/` into a temporary Cargo target directory (leaving the repository clean) and exercises all four gate outcomes against `score_telemetry_batch` in [host_app.py](examples/pilot/host_app.py):

| Gate | Exercised subject | Expected verdict |
| --- | --- | --- |
| `healthy` | `score_telemetry_batch` + `hotpath_score_batch_clean` | `GO` (pure candidate, zero host callbacks, 10/10 differential cases match, large-batch speedup `>= 2.0x`, dual-path threshold and rollback pass) |
| `impure-sqlite` | `lookup_tenant_quota` | `HOLD` (accepts `sqlite3.Connection` and calls `.execute()`) |
| `host-callback` | `hotpath_score_batch_callback_trap` | `HOLD` (accepts `extern "C" fn` and executes callbacks back into Python) |
| `parity-drift` | `hotpath_score_batch_drifted` | `HOLD` (fails 4 of 10 differential cases: `nan_weight`, `inf_weight`, `negative_weight`, `malformed_extra_col`) |

## Install in OpenBot

Use an [OpenBot](https://github.com/nightly-labs/openbot) server with agent import enabled and a configured model provider. A live porting run requires target source paths, a reproducible workload or benchmark fixture, and Rust/host build tools in the shared workspace. You can also start immediately with the offline pilot or sanitized saved traces.

### 1. Import the release ZIP

1. Download `openbot-hotpath-rust-port-team.zip` from [Releases](https://github.com/abanach-com/openbot-hotpath-rust-port-team/releases) when published, or [build it locally](#build-the-zip).
2. In the target server’s **Server settings → Import**, select **Grok Bot**, then click **Choose export file** and pick the ZIP. Its root contains [openbot-import.json](openbot-import.json). [OpenBot import screen labels](https://github.com/nightly-labs/openbot/blob/main/packages/i18n/src/messages/en/import.ts)
3. Review the import preview and confirm all seven agents and the **Hotpath Rust Port** channel (`hotpath-rust-port`) led by **Soren — Hotpath Cutover Lead**. Verify the seven profiles, skills, workspace charters at `imported/AGENTS.md`, and channel membership. Optionally create a sidebar section and assign the seven profiles to it. [OpenBot agent import guide](https://github.com/nightly-labs/openbot/blob/main/docs/architecture/agents.md#agent-import)
4. Open [task templates](tasks/) and the [pilot guide](examples/pilot/README.md) from a checkout or extracted archive and attach or reference the target repository paths in your workspace.

### 2. Paste the setup prompt

Copy the complete prompt in [BOOTSTRAP.md](BOOTSTRAP.md) into a setup agent’s chat on your OpenBot server and grant access to the repository checkout or extracted ZIP.

### 3. Add a skill from GitHub

In **Marketplace → Skills**, paste a skill folder URL from the roster below into **Search, or paste a GitHub link**. Review the skill, select **Add to agents**, and attach it to an existing agent. Use Path 1 or Path 2 for full profiles, workspace charters, and channel wiring. Folder links target the published `main` branch. [OpenBot Marketplace labels](https://github.com/nightly-labs/openbot/blob/main/packages/i18n/src/messages/en/marketplace.ts)

## Team roster and skills

The [manifest](openbot-import.json) defines each agent’s proper name, profile title, full operating description, and workspace file bundle. OpenBot copies each agent’s `files/AGENTS.md` charter to `imported/AGENTS.md`.

| Agent | Profile title | Responsibility | Deliverable | Charter | GitHub skill folder |
| --- | --- | --- | --- | --- | --- |
| Soren — Hotpath Cutover Lead | Hotpath Scope, Gates, and Cutover Decisions | Sets porting scope and enforces final cutover gates. | GO or HOLD verdict with retest gates | [Charter](agents/lead/files/AGENTS.md) | [hotpath-rust-port-lead](https://github.com/abanach-com/openbot-hotpath-rust-port-team/tree/main/agents/lead/skills/hotpath-rust-port-lead) |
| Mina — Workload Profiler | CPU Hotspot Profiling and Pure-Candidate Ranking | Profiles mixed workloads and ranks CPU-bound candidates. | Ranked hotspot table and candidate shortlist | [Charter](agents/profiler/files/AGENTS.md) | [hotpath-rust-port-profiler](https://github.com/abanach-com/openbot-hotpath-rust-port-team/tree/main/agents/profiler/skills/hotpath-rust-port-profiler) |
| Devon — FFI Purity Auditor | Host-Callback Detection and Boundary Purity Audits | Audits host handles, `nm` imports, and `extern "C" fn` traps. | Purity audit report per candidate and symbol | [Charter](agents/purity/files/AGENTS.md) | [hotpath-rust-port-purity](https://github.com/abanach-com/openbot-hotpath-rust-port-team/tree/main/agents/purity/skills/hotpath-rust-port-purity) |
| Kael — Rust Kernel Engineer | Safe Rust Kernel and C-ABI Binding Implementation | Implements pure Rust `cdylib` kernels and C-ABI bindings. | Pinned crate, `Cargo.lock`, and compiled `cdylib` | [Charter](agents/kernel/files/AGENTS.md) | [hotpath-rust-port-kernel](https://github.com/abanach-com/openbot-hotpath-rust-port-team/tree/main/agents/kernel/skills/hotpath-rust-port-kernel) |
| Tessa — Differential Verifier | Golden-Trace and Edge-Case Differential Parity | Tests golden batches, Unicode, NaN/inf, overflow, and errors. | Differential parity report across all edge cases | [Charter](agents/parity/files/AGENTS.md) | [hotpath-rust-port-parity](https://github.com/abanach-com/openbot-hotpath-rust-port-team/tree/main/agents/parity/skills/hotpath-rust-port-parity) |
| Juno — Benchmark Gatekeeper | Wall-Clock, p95 Latency, and FFI Overhead Gates | Measures p50/p95 speedups and tiny-batch FFI crossover. | Speedup report and `min_ffi_bytes` threshold | [Charter](agents/bench/files/AGENTS.md) | [hotpath-rust-port-bench](https://github.com/abanach-com/openbot-hotpath-rust-port-team/tree/main/agents/bench/skills/hotpath-rust-port-bench) |
| Rowan — Cutover Packager | Dual-Path Fallback Shims, Lockfiles, and CI Packaging | Wires `min_ffi_bytes` guards, fallback toggles, and CI checks. | Dual-path shim and reproducible rollback check | [Charter](agents/packager/files/AGENTS.md) | [hotpath-rust-port-packager](https://github.com/abanach-com/openbot-hotpath-rust-port-team/tree/main/agents/packager/skills/hotpath-rust-port-packager) |

```mermaid
flowchart TD
    Owner["Repository owner"] --> Soren["Soren · Scope and cutover gates"]
    Soren --> Mina["Mina · Profile hotspots"]
    Mina --> Devon["Devon · Audit boundary purity"]
    Devon --> Kael["Kael · Build Rust cdylib kernel"]
    Kael --> DevonVerify["Devon · Verify zero host callbacks"]
    Kael --> Tessa["Tessa · Differential edge-case parity"]
    DevonVerify --> Juno["Juno · Wall-clock and FFI overhead"]
    Tessa --> Juno
    Juno --> Rowan["Rowan · Dual-path fallback and CI"]
    DevonVerify --> Decision["Soren · GO or HOLD"]
    Tessa --> Decision
    Juno --> Decision
    Rowan --> Decision
```

## Task templates

Start by giving **Soren** the target repository, workload fixture, and acceptance gates. Soren issues **GO** only when purity, differential parity, speedup, and rollback checks all pass on matched evidence, and **HOLD** when any gate fails or remains unverified.

1. [Define hotpath cutover gate](tasks/TASK-01-cutover-gate.md)
2. [Profile CPU hotspots](tasks/TASK-02-profile-hotspots.md)
3. [Audit FFI boundary purity](tasks/TASK-03-audit-ffi-purity.md)
4. [Implement safe Rust kernel](tasks/TASK-04-implement-rust-kernel.md)
5. [Verify differential parity](tasks/TASK-05-verify-differential-parity.md)
6. [Benchmark FFI overhead](tasks/TASK-06-benchmark-ffi-overhead.md)
7. [Package dual-path cutover](tasks/TASK-07-package-dual-path-cutover.md)

[Architecture](docs/ARCHITECTURE.md) · [Workflows](docs/WORKFLOWS.md)

## Build the ZIP

Run from the repository root with Python 3:

```sh
python3 scripts/build_openbot_zip.py
```

This writes `dist/openbot-hotpath-rust-port-team.zip` with `openbot-import.json` at archive root. [Packaging and verification](docs/WORKFLOWS.md#release-packaging)

[MIT License](LICENSE)
