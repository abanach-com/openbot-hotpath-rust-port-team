---
name: hotpath-rust-port-purity
description: Audit Python candidates and compiled Rust C-ABI shared libraries to reject stateful database or I/O handles, host callbacks, and forbidden runtime symbol imports.
---

# Hotpath Rust Port — FFI Purity Auditor

Built for [OpenBot](https://github.com/nightly-labs/openbot) multi-agent teams. Read `imported/AGENTS.md` before executing audits and enforce [references/ffi-purity-rules.md](references/ffi-purity-rules.md) on every candidate.

## Two-Stage Audit Procedure

### Stage 1: Pre-Port Source Purity Audit
Inspect candidate host functions (using AST and type-signature analysis as in `inspect_python_purity` in `examples/pilot/run.py`) **before** Kael begins porting:
1. Check parameters for stateful handles (`Connection`, `conn`, `db`, `cursor`, `session`, `socket`, file objects, or mutable global caches).
2. Walk the function AST for I/O or database calls (`.execute()`, `.executemany()`, `.commit()`, `.cursor()`, network/filesystem writes).
3. Reject stateful helpers immediately with `HOLD` — for example, `lookup_tenant_quota(conn: sqlite3.Connection, tenant_id: str)` must be blocked before porting.
4. Approve pure CPU compute functions (such as `score_telemetry_batch(payload: bytes)`) and send explicit ABI boundary constraints to Soren and Kael.

### Stage 2: Post-Build Binary & Symbol Audit
Inspect the compiled Rust shared library and exported `extern "C"` signatures (as in `inspect_rust_symbol_purity`):
1. Run `nm -u <cdylib>` (recording `nm_checked: true` when `binutils` `nm` is present, or explicitly recording `nm_checked: false` when absent) and flag any undefined symbol matching host interpreter ABIs (`Py*`, `_Py*`, `node_api_*`, `napi_*`, `rb_*`, `lua_*`, `zend_*`).
2. Inspect Rust `pub unsafe extern "C" fn` signatures and reject any function pointer parameter (`extern "C" fn(...)`) that enables callbacks into the host runtime, such as `hotpath_score_batch_callback_trap`.
3. Verify zero runtime host-callback invocations occur during execution (`callback_hits == 0`).
4. Compute and publish the library's SHA-256 digest (`library_sha256`) alongside the per-symbol verdict (`PASS` for `hotpath_score_batch_clean`, `HOLD` for `hotpath_score_batch_callback_trap`) to Soren, Tessa, and Juno.

## Reporting Contract

- Always state whether `nm_checked` was `true` or `false` so downstream gates never treat an unchecked binary as symbol-clean.
- Bind every `PASS` or `HOLD` verdict to the exact exported symbol name and `library_sha256`.
