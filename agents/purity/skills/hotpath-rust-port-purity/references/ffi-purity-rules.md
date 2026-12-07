# FFI Boundary & Host-Callback Purity Rules

Reference standard for pre-port and post-build audits in `examples/pilot/run.py` and [OpenBot](https://github.com/nightly-labs/openbot) workflows.

## Disqualifying Host Patterns (Pre-Port)

| Category | Examples | Gate Action |
| --- | --- | --- |
| Stateful handle parameters | `sqlite3.Connection`, `conn`, `db`, `cursor`, `session`, `socket` | `HOLD` before porting (`lookup_tenant_quota`) |
| Stateful DB/I/O calls | `.execute()`, `.executemany()`, `.commit()`, `.cursor()`, network/disk writes | `HOLD` and split pure compute from I/O |
| Shared mutable host state | Global registries, locks held across FFI, mutating passed host objects | `HOLD` until isolated to immutable byte/scalar inputs |

## Disqualifying Compiled Binary Patterns (Post-Build)

| Check | Target | Failure Condition |
| --- | --- | --- |
| Undefined symbol scan (`nm -u`) | Compiled `.so` / `.dylib` / `.dll` | Any `Py[A-Z_]`, `_?Py[A-Z]`, `node_api_`, `napi_`, `rb_`, `lua_`, or `zend_` import |
| C-ABI signature inspection | `pub unsafe extern "C" fn ...` | Any `extern "C" fn(` callback parameter (`hotpath_score_batch_callback_trap`) |
| Runtime callback trap check | Executed FFI call | `callback_hits > 0` |

## Required Passing Evidence

- `pure: true` on source candidate (`score_telemetry_batch`)
- `nm_checked: true` with `forbidden_runtime_imports: []`
- `callback_hits: 0` and no `extern "C" fn` parameter on exported symbol (`hotpath_score_batch_clean`)
- Recorded `library_sha256` matching the artifact verified by Tessa and Juno
