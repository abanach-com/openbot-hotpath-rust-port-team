# Telemetry Hotpath Rust Port Pilot

This offline pilot compiles a real Rust `cdylib` (`hotpath_telemetry_kernels`) with Cargo and exercises all five team gates against a Python reference implementation via `ctypes`. No external crates, network calls, or model credentials are required.

## Prerequisites

- Python 3.10 or newer (standard library only; `ctypes`, `cProfile`, `sqlite3`, `ast`)
- Rust toolchain (`cargo` and `rustc`) with `Cargo.lock` enforcement (`--locked`)
- `nm` (`binutils`) for shared-library undefined-symbol checks (optional fallback skips `nm` if absent and records `nm_checked: false`)

## Run the full matrix

From the repository root:

```sh
python3 examples/pilot/run.py --output pilot-report.json
```

The runner compiles `examples/pilot/rust_kernels/` into a temporary Cargo target directory (leaving the repository tree clean), profiles a mixed workload, evaluates every positive and negative gate, and prints the JSON report.

| Gate / Subject | Exercised condition | Expected verdict |
| --- | --- | --- |
| `healthy` (`score_telemetry_batch` + `hotpath_score_batch_clean`) | Pure Python candidate, zero forbidden `Py*` imports or callbacks, 10/10 differential cases match, `>= 2.0x` large-batch speedup, dual-path shim and rollback toggle pass | `GO` |
| `impure-sqlite` (`lookup_tenant_quota`) | Function accepts a `sqlite3.Connection` handle and runs `.execute()` ([fast-anything#200](https://github.com/EL4CTEO/fast-anything/issues/200)) | `HOLD` |
| `host-callback` (`hotpath_score_batch_callback_trap`) | Exported Rust C-ABI symbol accepts `extern "C" fn` and executes callbacks back into Python ([fast-anything#201](https://github.com/EL4CTEO/fast-anything/issues/201)) | `HOLD` |
| `parity-drift` (`hotpath_score_batch_drifted`) | Passes ordinary records but diverges on `NaN`, `inf`, negative weight, and extra-column malformed lines ([rust-anything#1883](https://github.com/erkamyaman/rust-anything/issues/1883)) | `HOLD` |

## Single-gate CI mode

Pass `--gate` to enforce a single cutover gate (exits `0` on `GO`, `1` on `HOLD`):

```sh
python3 examples/pilot/run.py --gate healthy
python3 examples/pilot/run.py --gate impure-sqlite
python3 examples/pilot/run.py --gate host-callback
python3 examples/pilot/run.py --gate parity-drift
```

## Differential test coverage

`Tessa — Differential Verifier` tests 10 deterministic cases against both `hotpath_score_batch_clean` and `hotpath_score_batch_drifted`:

1. Empty payload
2. 25-record golden UTF-8 batch
3. Multi-byte UTF-8 service identifiers (`api-東京`, `worker-ümlaut`)
4. CRLF line endings
5. `NaN` weight error parity (`ERR_NON_FINITE_FLOAT`)
6. `inf` weight error parity (`ERR_NON_FINITE_FLOAT`)
7. Negative weight error parity (`ERR_NON_FINITE_FLOAT`)
8. Malformed 5-column record error parity (`ERR_MALFORMED_RECORD`)
9. Invalid UTF-8 byte sequence error parity (`ERR_INVALID_UTF8`)
10. Unsigned 64-bit latency sum overflow parity (`ERR_OVERFLOW`)

## Dual-path fallback and threshold routing

`DualPathTelemetryScorer` in [host_app.py](host_app.py) keeps tiny payloads (`len(payload) < 1024` bytes) on the pure-Python path and dispatches larger batches to the compiled Rust `cdylib` when `HOTPATH_USE_RUST=1`. Setting `HOTPATH_USE_RUST=0` rolls back immediately to pure Python with matching output.
