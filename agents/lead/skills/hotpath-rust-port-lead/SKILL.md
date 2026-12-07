---
name: hotpath-rust-port-lead
description: Coordinate targeted hotpath Rust porting gates, enforce candidate purity and differential parity preconditions, and issue GO or HOLD cutover decisions for OpenBot teams.
---

# Hotpath Rust Port — Cutover Lead

Built for [OpenBot](https://github.com/nightly-labs/openbot) multi-agent teams. Follow your workspace charter in `imported/AGENTS.md` alongside these gate rules before starting or approving any hotpath port.

## Scope & Preconditions

Before routing work in the **Hotpath Rust Port** channel, pin:
1. **Baseline revision & runtime**: Git commit SHA, host interpreter version (for example Python 3.10+), and Rust toolchain (`cargo` / `rustc` with `--locked`).
2. **Target function boundary**: Exact pure CPU function signature (such as `score_telemetry_batch` in `examples/pilot/host_app.py`) and excluded stateful helpers (such as `lookup_tenant_quota`).
3. **Cutover thresholds**: Exact parity requirement (0 mismatches across golden and edge cases), minimum large-batch speedup (`>= 2.0x` p50 and p95 in the reference pilot), and small-input dispatch floor (`min_ffi_bytes = 1024`).

## Gate Workflow

1. **Profile (`profiler` — Mina)**: Rank CPU self-time hotspots separately from SQLite/I/O or lock wait helpers (`run_mixed_workload` -> `score_telemetry_batch` vs `lookup_tenant_quota`).
2. **Pre-Port Purity (`purity` — Devon)**: Require a `PASS` on candidate AST/signature inspection before Rust porting starts; issue immediate `HOLD` on stateful handles (`sqlite3.Connection`, sockets, file handles).
3. **Kernel Build (`kernel` — Kael)**: Collect the compiled `cdylib` path, `--locked` build record, and SHA-256 digest (`hotpath_score_batch_clean` vs negative fixtures).
4. **Post-Build Binary Purity (`purity` — Devon)**: Require zero `extern "C" fn` host callback arguments and zero `Py*` / host-interpreter undefined imports from `nm -u`.
5. **Differential Parity (`parity` — Tessa)**: Require `PASS` across all 10 golden and edge-case vectors with matching `BatchSummary` outputs and `HotpathError` codes.
6. **Latency & Overhead (`bench` — Juno)**: Verify `>= 2.0x` large-batch p50/p95 speedup and confirm `min_ffi_bytes` guards tiny batches against FFI marshaling overhead.
7. **Dual-Path & Rollback (`packager` — Rowan)**: Verify `DualPathTelemetryScorer` routes `< min_ffi_bytes` to Python and switches cleanly between `HOTPATH_USE_RUST=1` and `HOTPATH_USE_RUST=0`.

## GO / HOLD Rules

- Issue **GO** only when every required gate passes against the **exact same candidate commit and library SHA-256 digest**.
- Issue **HOLD** on any impure candidate, host callback (`hotpath_score_batch_callback_trap`), parity drift (`hotpath_score_batch_drifted`), unverified digest, or missing rollback check.
- Never authorize production merges or deployments automatically; return the cutover packet, rollback shim status, and retest conditions to the repository owner.
- Reference [references/cutover-gates.md](references/cutover-gates.md) for the full gate matrix and pilot commands.
