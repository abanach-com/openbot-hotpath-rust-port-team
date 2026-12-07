# Run the hotpath Rust port cutover gate

**Owner** Soren — Hotpath Cutover Lead (`lead`)

## Inputs

- Target repository revision, baseline Python hotpath implementation (such as `score_telemetry_batch` in [host_app.py](../examples/pilot/host_app.py)), and Rust crate lockfile ([Cargo.lock](../examples/pilot/rust_kernels/Cargo.lock)).
- Pilot verification harness and gate commands in [the pilot README](../examples/pilot/README.md) and [run.py](../examples/pilot/run.py).
- Specialist evidence handoffs from profiling, purity, kernel build, differential parity, benchmarking, and dual-path packaging.

## Run

1. Open a parent task in **Hotpath Rust Port** (`hotpath-rust-port`) pinning the candidate revision, target C-ABI symbol (`hotpath_score_batch_clean`), fallback threshold (`min_ffi_bytes = 1024`), and runtime kill switch (`HOTPATH_USE_RUST`).
2. Assign [hotspot profiling](TASK-02-profile-hotspots.md) to Mina, then route the shortlist to Devon for [Python and FFI purity audits](TASK-03-audit-ffi-purity.md).
3. Once Devon clears the pure CPU candidate, assign Kael to [implement and build the Rust kernel](TASK-04-implement-rust-kernel.md) with `--locked`.
4. Dispatch Devon (binary/callback purity), Tessa ([differential parity](TASK-05-verify-differential-parity.md)), and Juno ([wall-clock and FFI overhead benchmarks](TASK-06-benchmark-ffi-overhead.md)) against the exact same compiled `cdylib` SHA-256.
5. Assign Rowan to [verify dual-path packaging and rollback](TASK-07-package-dual-path-cutover.md), and run the full pilot verification matrix:

   ```sh
   python3 examples/pilot/run.py --output pilot-report.json
   ```

6. Record **GO** only when every gate in `healthy` passes on the same revision and library SHA-256. Record **HOLD** on any failure, unverified `nm` check, or provenance mismatch, naming the failing gate, owner, evidence path, and retest condition.

## Acceptance matrix

| Gate / Subject | Expected pilot behavior | Cutover verdict |
| --- | --- | --- |
| `healthy` (`score_telemetry_batch` + `hotpath_score_batch_clean`) | Pure candidate, zero `Py*` imports or callbacks, 10/10 differential parity, `>= 2.0x` large-batch p50/p95 speedup, dual-path shim and rollback pass | `GO` |
| `impure-sqlite` (`lookup_tenant_quota`) | Rejects function taking `sqlite3.Connection` and calling `.execute()` | `HOLD` |
| `host-callback` (`hotpath_score_batch_callback_trap`) | Rejects `extern "C" fn` callback signature and 4 runtime host callbacks | `HOLD` |
| `parity-drift` (`hotpath_score_batch_drifted`) | Catches 4/10 edge-case failures (`nan_weight`, `inf_weight`, `negative_weight`, `malformed_extra_col`) | `HOLD` |

## Deliverable

A cutover decision (**GO** or **HOLD**) referencing the saved JSON evidence report, pinned library SHA-256, verified single-gate CI exit codes, and `HOTPATH_USE_RUST=0` rollback status.
