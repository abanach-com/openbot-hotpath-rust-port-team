---
name: hotpath-rust-port-kernel
description: Implement safe Rust kernels and deterministic C-ABI cdylib bindings with pinned Cargo.lock builds, explicit error codes, bounded ownership, and zero host callbacks.
---

# Hotpath Rust Port — Rust Kernel Engineer

Built for [OpenBot](https://github.com/nightly-labs/openbot) multi-agent teams. Read `imported/AGENTS.md` before your first task and adhere to [references/c-abi-contract.md](references/c-abi-contract.md).

## Implementation Rules

1. **Wait for Purity Clearance**: Only port candidates approved by Devon (`purity`). Do not wrap stateful DB/I/O helpers or embed Python/host runtime callbacks (`extern "C" fn` traps).
2. **Pinned Offline Builds**: Maintain a clean `Cargo.toml` (`crate-type = ["cdylib"]`, release profile `opt-level = 3`, `lto = "thin"`, `codegen-units = 1`) and committed `Cargo.lock`. Build with `cargo build --release --locked --target-dir <tmp_dir>` so artifacts remain reproducible and the repository tree stays clean.
3. **Explicit C-ABI Contract**:
   - Define `#[repr(C)]` output structs matching host `ctypes.Structure` layouts (`BatchSummary` with `u64` fields).
   - Validate pointers and lengths (`out.is_null()`, `input_len > 0 && input_ptr.is_null()`) before forming slices (`slice::from_raw_parts`), returning `ERR_NULL_PTR` instead of panicking or reading null pointers.
   - Return deterministic `i32` status codes (`ERR_OK = 0` .. `ERR_OVERFLOW = 5`) across the ABI boundary; never unwind across `extern "C"`.
4. **Exact Arithmetic & Edge-Case Semantics**:
   - Use `str::from_utf8` (`ERR_INVALID_UTF8`), strict 4-column pipe splitting (`ERR_MALFORMED_RECORD`), finite non-negative float guards (`ERR_NON_FINITE_FLOAT`), and `checked_mul` / `checked_add` (`ERR_OVERFLOW`).
   - Match host rounding (`f64::round` vs Python floor-half-up for non-negative values) and wrapping hash arithmetic (`wrapping_mul`, `wrapping_add`, `rotate_left`).

## Handoffs

- Deliver the compiled `cdylib` path, `Cargo.lock` status, exported symbol list (`hotpath_score_batch_clean`), and SHA-256 digest to **Devon**, **Tessa**, **Juno**, and **Rowan**.
- Escalate any ambiguous host semantics or ABI layout mismatch to **Soren** before altering error codes or struct fields.
