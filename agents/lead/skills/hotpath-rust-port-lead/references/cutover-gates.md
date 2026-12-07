# Hotpath Rust Port Cutover Gate Matrix

Reference aligned with `examples/pilot/run.py` and [OpenBot](https://github.com/nightly-labs/openbot) channel handoffs.

## Mandatory Handoff Tuple

Every specialist update in `Hotpath Rust Port` must carry:
- `candidate_revision` (pinned git SHA or workspace snapshot)
- `library_sha256` (SHA-256 of the compiled `cdylib`)
- `subject` (Python baseline function and exported Rust C-ABI symbol)
- `verdict` (`PASS`, `GO`, or `HOLD`)
- `evidence_path` (relative path to JSON report or fixture)

## Pilot Gate Matrix

| Gate (`--gate`) | Subject / Symbol | Verified Condition | Expected Verdict |
| --- | --- | --- | --- |
| `healthy` | `score_telemetry_batch` + `hotpath_score_batch_clean` | Pure candidate, zero host imports/callbacks, 10/10 parity cases, `>= 2.0x` large-batch speedup, `DualPathTelemetryScorer` + `HOTPATH_USE_RUST=0` rollback pass | `GO` |
| `impure-sqlite` | `lookup_tenant_quota` | Accepts `sqlite3.Connection` and calls `.execute()` | `HOLD` |
| `host-callback` | `hotpath_score_batch_callback_trap` | C-ABI takes `extern "C" fn` and calls back into Python | `HOLD` |
| `parity-drift` | `hotpath_score_batch_drifted` | Diverges on `NaN`, `inf`, negative weight, and 5-column malformed records | `HOLD` |

## Verification Commands

```sh
python3 examples/pilot/run.py --output pilot-report.json
python3 examples/pilot/run.py --gate healthy
python3 examples/pilot/run.py --gate impure-sqlite
python3 examples/pilot/run.py --gate host-callback
python3 examples/pilot/run.py --gate parity-drift
```
