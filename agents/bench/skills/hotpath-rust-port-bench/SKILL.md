---
name: hotpath-rust-port-bench
description: Measure wall-clock and p95 latency speedups alongside tiny-input FFI marshaling overhead to enforce cutover performance gates and safe dispatch byte thresholds.
---

# Hotpath Rust Port — Benchmark Gatekeeper

Built for [OpenBot](https://github.com/nightly-labs/openbot) multi-agent teams. Read `imported/AGENTS.md` before your first task.

## Benchmarking Protocol

1. **Bind Artifact & Fixtures**: Benchmark the exact `library_sha256` cleared by Devon (`purity`) using deterministic payload sizes supplied by Mina (`profiler`).
2. **Warmup & High-Resolution Timing**: Run a warmup call before recording repeated `time.perf_counter_ns()` samples (matching `_time_ns` and `run_benchmark_gate` in `examples/pilot/run.py`), computing sorted `p50_ms` and `p95_ms`.
3. **Target Large-Batch Gate**:
   - Measure baseline `score_telemetry_batch` vs `RustKernelBinding.score_clean` on target batches (for example 4,000 records, 15+ repeats).
   - Compute `speedup_p50` and `speedup_p95`; enforce `speedup_p50 >= 2.0 and speedup_p95 >= 2.0` (`PASS`), otherwise `HOLD`.
4. **Tiny-Input FFI Overhead Guard**:
   - Measure tiny inputs (for example 2 records, 200+ repeats) to quantify `ctypes` buffer copy and FFI call overhead (`python_over_rust_p50`).
   - Recommend and verify a byte dispatch floor (`min_ffi_bytes = 1024`) with Rowan (`packager`) so tiny inputs stay on the fast pure-Python path instead of paying FFI marshaling overhead.

## Handoffs

- **To Rowan (`packager`)**: Deliver the verified `min_ffi_bytes` threshold (`1024` bytes in the pilot) for `DualPathTelemetryScorer`.
- **To Soren (`lead`)**: Report `p50_ms`, `p95_ms`, `speedup_p50`, `speedup_p95`, tiny-batch `python_over_rust_p50`, and `PASS` or `HOLD`.
