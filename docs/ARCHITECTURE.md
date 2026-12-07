# Architecture

The **Hotpath Rust Port** channel coordinates seven [OpenBot](https://github.com/nightly-labs/openbot) specialists to isolate pure CPU-bound Python hotpaths, compile safe Rust `cdylib` kernels across a C-ABI boundary, and gate cutover behind independent purity, parity, latency, and rollback checks. [rust-anything#1883](https://github.com/erkamyaman/rust-anything/issues/1883) · [fast-anything#200](https://github.com/EL4CTEO/fast-anything/issues/200) · [fast-anything#201](https://github.com/EL4CTEO/fast-anything/issues/201)

## Routing and ownership

| Handoff | What the next owner receives |
| --- | --- |
| Soren → Mina | Approved repository revision, target workload fixture, speedup threshold, and cutover constraints |
| Mina → Devon | Ranked CPU hotspot list (`cProfile` / flamegraph metrics) and candidate function signatures |
| Devon → Kael | Purity clearance for pure candidates, explicit **HOLD** rejections for stateful/I/O handles, and forbidden-callback boundary rules |
| Kael → Devon, Tessa | Pinned `Cargo.toml` and `Cargo.lock`, Rust `cdylib` source and compiled shared library, and C-ABI binding shim |
| Devon → Juno, Soren | Symbol audit (`nm -u` undefined-symbol check, `extern "C" fn` inspection, and callback invocation trace) |
| Tessa → Juno, Soren | Differential parity report covering golden batches, Unicode, CRLF, `NaN`/`inf`, negative numbers, malformed records, invalid UTF-8, and overflow |
| Juno → Rowan, Soren | Large-batch p50/p95 speedup ratios, tiny-batch FFI crossover comparison, and recommended `min_ffi_bytes` cutoff |
| Rowan → Soren | Dual-path `DualPathTelemetryScorer` routing check (`min_ffi_bytes`), `HOTPATH_USE_RUST=0` rollback verification, and CI gate output |

## Purity and boundary gates

A candidate must pass two independent boundary checks before benchmarks or differential results count toward **GO**:

1. **Host-candidate purity (pre-port)**: Devon inspects Python candidate ASTs and signatures to reject functions that accept stateful handles (`sqlite3.Connection`, database cursors, sessions, or sockets) or invoke `.execute()` / `.commit()`. In the pilot, `lookup_tenant_quota` fails this check with **HOLD** ([fast-anything#200](https://github.com/EL4CTEO/fast-anything/issues/200)).
2. **Compiled `cdylib` purity (post-port)**: Devon inspects exported Rust C-ABI signatures for `extern "C" fn` callback parameters, scans undefined dynamic symbols via `nm -u` for host runtime hooks (`Py*`, `napi_`, `rb_`, `lua_`, `zend_`), and verifies zero runtime callbacks back into Python. In the pilot, `hotpath_score_batch_callback_trap` fails this check with **HOLD** ([fast-anything#201](https://github.com/EL4CTEO/fast-anything/issues/201)).

## Parity, FFI overhead, and rollback

- **Differential parity**: Tessa executes identical byte payloads and error-code assertions across the Python baseline and the Rust kernel. Passing ordinary golden records is insufficient; kernels must match error codes on `NaN`, `inf`, negative weights, malformed extra columns, invalid UTF-8, and `u64` overflow ([rust-anything#1883](https://github.com/erkamyaman/rust-anything/issues/1883)).
- **Tiny-batch FFI threshold**: Crossing Python `ctypes` marshaling adds fixed per-call overhead. Juno measures both target large batches (requiring `>= 2.0x` p50 and p95 speedup in the pilot) and tiny payloads to establish `min_ffi_bytes` (set to `1024` bytes in `DualPathTelemetryScorer`).
- **Dual-path rollback**: Rowan ensures callers route payloads below `min_ffi_bytes` to the pure-Python path and support immediate rollback via `HOTPATH_USE_RUST=0` without changing output semantics.

## Evidence traceability

Record the repository revision, compiled library SHA-256, Python and Rust toolchain versions, `Cargo.lock` status, and run ID on every gate report. Keep profiling, purity, parity, latency, and rollback evidence separately traceable so a speedup never masks a callback trap or edge-case divergence. [Install options](../README.md#install-in-openbot) · [Execution workflow](WORKFLOWS.md)
