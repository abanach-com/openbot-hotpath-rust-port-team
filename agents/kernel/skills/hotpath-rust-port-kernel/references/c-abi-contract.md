# C-ABI & Memory Ownership Contract

Aligned with `examples/pilot/rust_kernels/src/lib.rs` and `examples/pilot/host_app.py`.

## Output Struct (`BatchSummary`)

Both Rust (`#[repr(C)]`) and Python (`ctypes.Structure`) must declare identical field order and widths:

| Field | Rust Type | Python `ctypes` Type |
| --- | --- | --- |
| `record_count` | `u64` | `ctypes.c_uint64` |
| `error_count` | `u64` | `ctypes.c_uint64` |
| `total_latency_us` | `u64` | `ctypes.c_uint64` |
| `max_latency_us` | `u64` | `ctypes.c_uint64` |
| `digest` | `u64` | `ctypes.c_uint64` |
| `weighted_score_x1000` | `u64` | `ctypes.c_uint64` |

## Status Codes (`i32`)

| Constant | Code | Trigger |
| --- | --- | --- |
| `ERR_OK` | `0` | Success (`*out` populated) |
| `ERR_NULL_PTR` | `1` | `out.is_null()` or (`input_len > 0 && input_ptr.is_null()`) |
| `ERR_INVALID_UTF8` | `2` | Input bytes fail UTF-8 validation |
| `ERR_MALFORMED_RECORD` | `3` | Column count != 4, empty service, or invalid integer/float token |
| `ERR_NON_FINITE_FLOAT` | `4` | `NaN`, `inf`, negative weight, or scaled weight out of `u64` bounds |
| `ERR_OVERFLOW` | `5` | `checked_mul` or `checked_add` overflow on `u64` totals |

## Ownership & Safety Guarantees

- Caller retains ownership of `input_ptr[0..input_len]` and `out`; Rust borrows slices read-only for the call duration and never retains pointers or allocates host objects.
- Exported production symbols (such as `hotpath_score_batch_clean`) take only `(input_ptr: *const u8, input_len: usize, out: *mut BatchSummary) -> i32` and never accept `extern "C" fn` callbacks.
