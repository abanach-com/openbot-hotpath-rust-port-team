# Implement safe Rust kernel and C-ABI binding

**Owner** Kael — Rust Kernel Engineer (`kernel`)

## Inputs

- Pure CPU candidate specification cleared in [the FFI purity audit](TASK-03-audit-ffi-purity.md).
- Reference Python implementation (`score_telemetry_batch`) and `RustKernelBinding` contract in [host_app.py](../examples/pilot/host_app.py).
- Crate manifest ([Cargo.toml](../examples/pilot/rust_kernels/Cargo.toml)), lockfile ([Cargo.lock](../examples/pilot/rust_kernels/Cargo.lock)), and kernel source ([lib.rs](../examples/pilot/rust_kernels/src/lib.rs)).

## Run

1. Define matching C-ABI layout (`#[repr(C)] pub struct BatchSummary`) and deterministic `i32` error codes (`ERR_OK = 0` through `ERR_OVERFLOW = 5`) across `rust_kernels/src/lib.rs` and `host_app.py`.
2. Implement `hotpath_score_batch_clean` in `rust_kernels/src/lib.rs` using checked integer arithmetic (`checked_add`, `checked_mul`), strict UTF-8 validation, strict 4-column pipe splitting, and finite non-negative weight checks. Keep `host_score_cb` unused (`None`) and never coerce invalid inputs.
3. Implement `RustKernelBinding` in `host_app.py` with explicit `ctypes` `argtypes`/`restype`, raising `HotpathError(code, message)` on non-zero return codes.
4. Compile offline into a temporary target directory using the pinned lockfile:

   ```sh
   cargo build --release --locked --target-dir <temp-dir>
   ```

5. Hand the built `cdylib` path, SHA-256, and `RustKernelBinding` to Devon ([purity](TASK-03-audit-ffi-purity.md)), Tessa ([parity](TASK-05-verify-differential-parity.md)), and Juno ([benchmarks](TASK-06-benchmark-ffi-overhead.md)) via Soren.

## Acceptance criteria

- `cargo build --release --locked` succeeds offline without modifying `Cargo.lock` or polluting the repository tree.
- Every raw pointer dereference is guarded against null pointers and zero-length edge cases.
- Kernel exports `hotpath_score_batch_clean` with zero host callbacks and matching `BatchSummary` / `HotpathError` semantics.

## Deliverable

Reproducible `cdylib` artifact, SHA-256, `Cargo.lock`-pinned Rust crate, and updated `RustKernelBinding` ready for parallel verification.
