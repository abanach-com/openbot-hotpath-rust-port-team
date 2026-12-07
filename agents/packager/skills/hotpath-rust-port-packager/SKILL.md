---
name: hotpath-rust-port-packager
description: Build dual-path feature-flag fallback shims, threshold-guarded FFI dispatch, locked Cargo packaging, and instant pure-host rollback verification bundles.
---

# Hotpath Rust Port — Cutover Packager

Built for [OpenBot](https://github.com/nightly-labs/openbot) multi-agent teams. Read `imported/AGENTS.md` before your first task.

## Packaging & Rollback Requirements

1. **Dual-Path Shim (`DualPathTelemetryScorer`)**:
   - Preserve exact caller signatures and return shapes while routing `len(payload) >= min_ffi_bytes` (`1024` bytes by default) to `RustKernelBinding.score_clean` (`"rust-ffi"`) when enabled.
   - Route inputs below `min_ffi_bytes` to `score_telemetry_batch` (`"python-fallback"`) so tiny calls avoid FFI overhead.
2. **Instant Feature-Flag Rollback (`HOTPATH_USE_RUST`)**:
   - Default to `"1"` only when a valid binding is loaded; honor `HOTPATH_USE_RUST=0` (and explicit `use_rust=False`) to revert immediately to `"python-fallback"` with zero code changes or redeploys.
   - Verify `res_large_rust == res_large_py` and `res_tiny_default == score_telemetry_batch(tiny_payload)` (as in `run_cutover_packaging_check` in `examples/pilot/run.py`).
3. **Deterministic Cargo Lockfile & Clean Tree**:
   - Confirm `Cargo.lock` is present and `cargo build --release --locked` succeeds into an isolated target directory without dirtying the repository.
   - Package no build caches, `target/` directories, `.env*` files, or secret tokens.

## Handoffs

- Deliver the verified dual-path check (`large_enabled_path`, `large_rollback_path`, `tiny_guarded_path`, `parity_across_paths`, `min_ffi_bytes`) and `library_sha256` to **Soren (`lead`)** for the final `GO` or `HOLD` cutover decision.
- Do not merge or deploy to production without explicit owner authorization.
