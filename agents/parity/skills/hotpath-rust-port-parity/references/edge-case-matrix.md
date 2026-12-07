# Differential Parity Edge-Case Matrix

Reference vectors from `run_differential_parity` in `examples/pilot/run.py` for [OpenBot](https://github.com/nightly-labs/openbot) parity verification.

| Case ID | Input Condition | Expected Outcome (`score_telemetry_batch` & `hotpath_score_batch_clean`) | Drifted Kernel Behavior (`hotpath_score_batch_drifted`) |
| --- | --- | --- | --- |
| `empty` | `b""` | `("ok", record_count=0, digest=FNV_OFFSET_BASIS)` | Matches |
| `golden_small` | 25 synthetic UTF-8 records | `("ok", exact BatchSummary)` | Matches |
| `utf8_multibyte` | `api-東京`, `worker-ümlaut` | `("ok", exact BatchSummary)` | Matches |
| `crlf_trailing_newline` | `\r\n` terminated records | `("ok", exact BatchSummary)` | Matches |
| `nan_weight` | `svc-a\|200\|100\|NaN\n` | `("err", ERR_NON_FINITE_FLOAT=4)` | Diverges (substitutes `0.0`) -> `HOLD` |
| `inf_weight` | `svc-a\|200\|100\|inf\n` | `("err", ERR_NON_FINITE_FLOAT=4)` | Diverges (substitutes `0.0`) -> `HOLD` |
| `negative_weight` | `svc-a\|200\|100\|-0.5\n` | `("err", ERR_NON_FINITE_FLOAT=4)` | Diverges (substitutes `0.0`) -> `HOLD` |
| `malformed_extra_col` | `svc-a\|200\|100\|1.0\|extra\n` | `("err", ERR_MALFORMED_RECORD=3)` | Diverges (ignores 5th column) -> `HOLD` |
| `invalid_utf8` | `b"svc-\xff\|200\|100\|1.0\n"` | `("err", ERR_INVALID_UTF8=2)` | Matches |
| `overflow_total_latency` | Two records with `1 << 63` latency | `("err", ERR_OVERFLOW=5)` | Matches |
