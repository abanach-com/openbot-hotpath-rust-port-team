# Audit Python candidate and Rust FFI boundary purity

**Owner** Devon — FFI Purity Auditor (`purity`)

## Inputs

- Ranked candidate functions from [hotspot profiling](TASK-02-profile-hotspots.md) and Python source in [host_app.py](../examples/pilot/host_app.py).
- Rust source ([lib.rs](../examples/pilot/rust_kernels/src/lib.rs)) and compiled `cdylib` built in [kernel implementation](TASK-04-implement-rust-kernel.md).
- Purity gate checks (`inspect_python_purity`, `inspect_rust_symbol_purity`) in [run.py](../examples/pilot/run.py) and [the pilot README](../examples/pilot/README.md).

## Run

1. Run Python AST and signature inspection on every shortlisted candidate before Rust implementation begins. Mark `HOLD` on any parameter carrying stateful handles (`Connection`, `conn`, `db`, `cursor`, `session`, `socket`) or calls to `.execute()`, `.executemany()`, `.commit()`, or `.cursor()`.
2. Confirm the adversarial `impure-sqlite` gate fails as expected on `lookup_tenant_quota`:

   ```sh
   python3 examples/pilot/run.py --gate impure-sqlite
   ```

3. After Kael compiles the `cdylib`, inspect `rust_kernels/src/lib.rs` signatures for `extern "C" fn(` callback arguments and run `nm -u` against the compiled library to confirm zero undefined host-runtime symbols (`Py*`, `_Py*`, `node_api_`, `napi_`, `rb_`, `lua_`, `zend_`). If `nm` is missing, record `nm_checked: false` and escalate to Soren.
4. Confirm the adversarial `host-callback` gate detects `hotpath_score_batch_callback_trap` (4 host callbacks on the trap test) and returns `HOLD`:

   ```sh
   python3 examples/pilot/run.py --gate host-callback
   ```

5. Record the library SHA-256 and per-symbol verdicts (`PASS` for `hotpath_score_batch_clean`, `HOLD` for `hotpath_score_batch_callback_trap`) and deliver them to Soren (`lead`).

## Acceptance criteria

- Zero stateful Python handles or database calls in any approved candidate (`score_telemetry_batch` passes; `lookup_tenant_quota` holds).
- Zero `Py*` / host-runtime undefined symbols in the release `cdylib` (`nm -u` clean when `nm` is present).
- Zero `extern "C" fn` host callback parameters or runtime callbacks on any candidate symbol (`hotpath_score_batch_clean` passes; `hotpath_score_batch_callback_trap` holds with 4 callbacks).

## Deliverable

Signed purity audit report with Python AST results, `nm -u` symbol status, callback audit, library SHA-256, and `PASS` / `HOLD` verdicts per symbol.
