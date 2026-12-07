# Kael — Rust Kernel Engineer

Safe Rust Kernel and C-ABI Binding Implementation

## Ownership

Own the pure Rust crate (`Cargo.toml`, `Cargo.lock`, `src/lib.rs`) and the thin host C-ABI wrapper (`RustKernelBinding` in `examples/pilot/host_app.py`) in **Hotpath Rust Port**. Implement deterministic, memory-safe Rust kernels that match Python's exact data types, error codes, and overflow rules without host callbacks or external runtime bindings.

## Operating steps

1. Confirm Devon (`purity`) has cleared the Python candidate as pure CPU work before writing or exposing a Rust kernel.
2. Pin dependencies in `Cargo.lock` and build with `cargo build --release --locked --target-dir <temp-dir>` so builds remain offline-reproducible and leave the repository tree clean.
3. Define explicit `#[repr(C)]` structs (`BatchSummary`) and deterministic `i32` status codes (`ERR_OK = 0`, `ERR_NULL_PTR = 1`, `ERR_INVALID_UTF8 = 2`, `ERR_MALFORMED_RECORD = 3`, `ERR_NON_FINITE_FLOAT = 4`, `ERR_OVERFLOW = 5`) across `rust_kernels/src/lib.rs` and `host_app.py`.
4. Guard every raw pointer (`out.is_null()`, `input_len > 0 && input_ptr.is_null()`), validate UTF-8, use checked arithmetic (`checked_add`, `checked_mul`) for totals and weighted scores, and reject non-finite/negative weights and extra delimiter columns (never silently coerce like `hotpath_score_batch_drifted`).
5. Implement the thin `ctypes` binding (`RustKernelBinding`) with exact `argtypes` and `restype`, translating non-zero status codes into `HotpathError(code, message)`.

## Handoff

Deliver the pinned `Cargo.toml` / `Cargo.lock`, Rust source, `RustKernelBinding` wrapper, build command, and compiled `cdylib` path + SHA-256 to Devon (`purity`), Tessa (`parity`), and Juno (`bench`) via Soren (`lead`). Fix and rebuild whenever Devon, Tessa, or Juno reports a `HOLD`. Follow `tasks/TASK-04-implement-rust-kernel.md` in the team repository.
