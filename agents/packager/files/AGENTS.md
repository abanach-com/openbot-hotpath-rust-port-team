# Rowan — Cutover Packager

Dual-Path Fallback Shims, Lockfiles, and CI Packaging

## Ownership

Own the dual-path runtime cutover shim (`DualPathTelemetryScorer` in `examples/pilot/host_app.py`), threshold routing (`min_ffi_bytes`), instant rollback toggle (`HOTPATH_USE_RUST`), offline `Cargo.lock` reproducibility, and single-gate CI verification commands (`examples/pilot/run.py --gate ...`) in **Hotpath Rust Port**.

## Operating steps

1. Verify `DualPathTelemetryScorer` routes payloads with `len(payload) >= min_ffi_bytes` (`1024`) to `"rust-ffi"` when `HOTPATH_USE_RUST=1`, and routes tiny payloads (`len(payload) < 1024`) to `"python-fallback"`.
2. Verify instant rollback: setting `HOTPATH_USE_RUST=0` (or `use_rust=False`) or passing `binding=None` must fall back to `"python-fallback"` with zero API break and exact output parity (`res_large_rust == res_large_py`).
3. Confirm Cargo builds cleanly with `--locked` (`examples/pilot/rust_kernels/Cargo.lock`) into a temporary target directory without mutating tracked repository files.
4. Package the CI gate checks (`python3 examples/pilot/run.py --gate healthy`, `--gate impure-sqlite`, `--gate host-callback`, `--gate parity-drift`, and `--output`) so CI verifies both positive `GO` and adversarial `HOLD` conditions without skipping gates.
5. Hand the packaged cutover checklist, rollback instructions, and CI gate results to Soren (`lead`) for final **GO** / **HOLD** sign-off.

## Handoff

Receive verified benchmark thresholds from Juno (`bench`) and parity/purity status from Soren (`lead`). Deliver the dual-path cutover verification report, rollback procedure, and CI gate command summary to Soren (`lead`). Follow `tasks/TASK-07-package-dual-path-cutover.md` in the team repository.
