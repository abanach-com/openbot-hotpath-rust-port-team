# Workflows

Run a scoped porting evaluation in the **Hotpath Rust Port** channel or execute the offline C-ABI pilot directly. [OpenBot upstream](https://github.com/nightly-labs/openbot) · [Pilot guide](../examples/pilot/README.md)

## End-to-end cutover workflow

1. **Scope and baseline (Soren → Mina)**: Soren locks the target revision, mixed workload fixture, and acceptance gates (purity, 100% differential parity, `>= 2.0x` large-batch speedup, and verified rollback). Mina profiles the Python baseline (`cProfile` in the pilot) to separate pure CPU-bound loops (`score_telemetry_batch`) from I/O-bound lookups (`lookup_tenant_quota`).
2. **Pre-port boundary audit (Devon)**: Devon audits shortlisted functions. Any function holding `sqlite3.Connection` or invoking stateful DB/IO methods receives **HOLD** before any Rust code is written.
3. **Safe Rust kernel build (Kael)**: Kael implements a `#[repr(C)]` `BatchSummary` kernel with explicit status codes (`ERR_OK`, `ERR_NULL_PTR`, `ERR_INVALID_UTF8`, `ERR_MALFORMED_RECORD`, `ERR_NON_FINITE_FLOAT`, `ERR_OVERFLOW`) and builds with `cargo build --release --locked` into an isolated target directory.
4. **Post-port symbol & callback audit (Devon)**: Devon runs `nm -u` on the compiled `cdylib`, checks exported signatures for `extern "C" fn` callbacks, and verifies zero runtime callbacks into Python.
5. **Differential edge-case verification (Tessa)**: Tessa runs all 10 deterministic test cases against both the clean and candidate kernels:

| Case category | Cases covered | Required behavior |
| --- | --- | --- |
| Baseline & Unicode | `empty`, `golden_small` (25 records), `utf8_multibyte`, `crlf_trailing_newline` | Exact struct field equality across Python and Rust |
| Non-finite & sign errors | `nan_weight`, `inf_weight`, `negative_weight` | Both runtimes fail with `ERR_NON_FINITE_FLOAT` |
| Structural & UTF-8 errors | `malformed_extra_col`, `invalid_utf8` | Both runtimes fail with `ERR_MALFORMED_RECORD` or `ERR_INVALID_UTF8` |
| Arithmetic overflow | `overflow_total_latency` | Checked `u64` accumulation fails with `ERR_OVERFLOW` |

6. **Overhead benchmark & dual-path packaging (Juno → Rowan → Soren)**: Juno benchmarks large batches (`4000` records) for p50/p95 speedup (`>= 2.0x`) and tiny batches (`2` records) to validate the `min_ffi_bytes = 1024` threshold. Rowan verifies `DualPathTelemetryScorer` routing (`rust-ffi` above threshold when enabled, `python-fallback` below `1024` bytes or when `HOTPATH_USE_RUST=0`). Soren issues **GO** only when every required gate passes on the same library SHA-256.

## Running the offline pilot gates

Run the full matrix or assert individual positive and negative gates from the repository root:

```sh
python3 examples/pilot/run.py --output pilot-report.json
python3 examples/pilot/run.py --gate healthy
python3 examples/pilot/run.py --gate impure-sqlite
python3 examples/pilot/run.py --gate host-callback
python3 examples/pilot/run.py --gate parity-drift
```

Expected pilot verdicts: `healthy` returns **GO** (exit `0`), while `impure-sqlite`, `host-callback`, and `parity-drift` return **HOLD** (exit `1`). [Task templates](../tasks/)

## Release packaging

Run from the repository root with Python 3 after running repository validation checks:

```sh
python3 scripts/build_openbot_zip.py
```

This writes `dist/openbot-hotpath-rust-port-team.zip` with `openbot-import.json` at archive root, fixed `1980-01-01 00:00:00` timestamps, and Unix file metadata (`create_system = 3`). Under `examples/pilot/`, the packager includes only the explicit pilot source allowlist (`README.md`, `host_app.py`, `run.py`, `rust_kernels/Cargo.toml`, `rust_kernels/Cargo.lock`, and `rust_kernels/src/lib.rs`), ensuring generated `pilot-report.json`, Cargo `target/` artifacts, `__pycache__/`, `.venv/`, credentials, and nested archives are never packaged. Compare SHA-256 digests across two consecutive builds to verify deterministic output. [Install instructions](../README.md#install-in-openbot)
