# Benchmark wall-clock speedup and tiny-input FFI overhead

**Owner** Juno — Benchmark Gatekeeper (`bench`)

## Inputs

- Purity-cleared and parity-verified `cdylib` from [the FFI purity audit](TASK-03-audit-ffi-purity.md) and [differential parity](TASK-05-verify-differential-parity.md).
- Benchmark harness (`run_benchmark_gate`) in [run.py](../examples/pilot/run.py) and baseline in [host_app.py](../examples/pilot/host_app.py).

## Run

1. Run warmup calls followed by `time.perf_counter_ns()` timing loops on both `score_telemetry_batch` (Python) and `binding.score_clean` (Rust `cdylib`).
2. Measure the large target workload (4,000 records, 15 repeats after warmup) and compute `p50_ms`, `p95_ms`, `speedup_p50`, and `speedup_p95`.
3. Verify the cutover performance bar: `speedup_p50 >= 2.0` and `speedup_p95 >= 2.0`. Mark `HOLD` if either metric falls below `2.0x`.
4. Measure the tiny workload (2 records, 200 repeats after warmup) to quantify ctypes FFI call overhead (`python_over_rust_p50`) and validate the minimum dispatch threshold (`recommended_min_ffi_bytes = 1024`).
5. Hand the timing metrics and recommended `min_ffi_bytes` threshold to Soren (`lead`) and Rowan ([packaging](TASK-07-package-dual-path-cutover.md)).

## Acceptance criteria

- Large batch (4,000 records) achieves `speedup_p50 >= 2.0` and `speedup_p95 >= 2.0` (`PASS`).
- Tiny batch (2 records) overhead is explicitly measured and used to justify `min_ffi_bytes = 1024`.
- Measurements come from the same library SHA-256 passed by Tessa and Devon.

## Deliverable

Benchmark evidence JSON containing `large_batch` and `tiny_batch` latency distributions (`p50_ms`, `p95_ms`), speedup ratios, `recommended_min_ffi_bytes`, and `PASS` / `HOLD` status.
