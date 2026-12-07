# Package dual-path fallback shim and CI cutover gates

**Owner** Rowan — Cutover Packager (`packager`)

## Inputs

- Verified threshold (`min_ffi_bytes = 1024`) from [the benchmark gate](TASK-06-benchmark-ffi-overhead.md) and passing parity/purity status from [the cutover gate](TASK-01-cutover-gate.md).
- `DualPathTelemetryScorer` in [host_app.py](../examples/pilot/host_app.py), [Cargo.lock](../examples/pilot/rust_kernels/Cargo.lock), and gate runner in [run.py](../examples/pilot/run.py).

## Run

1. Verify `DualPathTelemetryScorer` dispatches payloads with `len(payload) >= 1024` to `"rust-ffi"` when `HOTPATH_USE_RUST=1` and keeps tiny payloads (`len(payload) < 1024`) on `"python-fallback"`.
2. Verify instant rollback: setting `HOTPATH_USE_RUST=0` (or `use_rust=False`) routes large payloads to `"python-fallback"` with exact output parity (`res_large_rust == res_large_py`).
3. Verify offline lockfile reproducibility (`cargo build --release --locked`) leaves no untracked build artifacts inside the repository.
4. Execute the single-gate CI commands documented in [the pilot README](../examples/pilot/README.md) and record each exit code:

   ```sh
   python3 examples/pilot/run.py --gate healthy
   python3 examples/pilot/run.py --gate impure-sqlite
   python3 examples/pilot/run.py --gate host-callback
   python3 examples/pilot/run.py --gate parity-drift
   ```

5. Hand the verified dual-path packaging report, rollback steps, and CI gate exit status to Soren (`lead`) for final **GO** / **HOLD** sign-off.

## Acceptance criteria

- Large payload uses `"rust-ffi"` when enabled, `"python-fallback"` when `HOTPATH_USE_RUST=0`, and produces identical dictionaries across both paths.
- Tiny payload (`< 1024` bytes) stays on `"python-fallback"` even when `HOTPATH_USE_RUST=1`.
- `--gate healthy` exits `0` (`GO`); `--gate impure-sqlite`, `--gate host-callback`, and `--gate parity-drift` each exit `1` (`HOLD`).

## Deliverable

Cutover packaging report with verified routing paths, `HOTPATH_USE_RUST=0` rollback confirmation, `--locked` build confirmation, and CI gate results sent to Soren.
