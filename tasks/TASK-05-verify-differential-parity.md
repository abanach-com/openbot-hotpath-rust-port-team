# Verify differential parity across golden and edge cases

**Owner** Tessa — Differential Verifier (`parity`)

## Inputs

- Compiled Rust `cdylib` and `RustKernelBinding` from [kernel implementation](TASK-04-implement-rust-kernel.md).
- Python reference function `score_telemetry_batch` in [host_app.py](../examples/pilot/host_app.py).
- Differential harness (`run_differential_parity`) in [run.py](../examples/pilot/run.py) and case list in [the pilot README](../examples/pilot/README.md).

## Run

1. Execute all 10 deterministic differential cases against both `score_telemetry_batch` and `binding.score_clean`: `empty`, `golden_small` (25 records), `utf8_multibyte` (`api-東京`, `worker-ümlaut`), `crlf_trailing_newline`, `nan_weight`, `inf_weight`, `negative_weight`, `malformed_extra_col`, `invalid_utf8`, and `overflow_total_latency`.
2. Verify exact equality on both normal `BatchSummary` dictionaries and `HotpathError.code` error tuples—never relax float or integer comparisons.
3. Run the adversarial `parity-drift` check against `hotpath_score_batch_drifted` to confirm the harness catches edge-case drift (4 of 10 cases failing: `nan_weight`, `inf_weight`, `negative_weight`, `malformed_extra_col`):

   ```sh
   python3 examples/pilot/run.py --gate parity-drift
   ```

4. Report any mismatch with case name, Python result, and Rust result back to Kael (`kernel`) and Soren (`lead`).
5. Deliver the passing `clean_kernel` verdict (`10/10` matched) and library SHA-256 to Soren (`lead`) and Rowan ([packaging](TASK-07-package-dual-path-cutover.md)).

## Acceptance criteria

- `clean_kernel` achieves `10/10` exact matches (`PASS`) on normal outputs and `ERR_*` status codes.
- `drifted_kernel` reliably triggers `HOLD` on the 4 injected drift cases (`parity-drift` exits `1`).
- Verification ties directly to the exact `cdylib` SHA-256 evaluated by Devon and Juno.

## Deliverable

Differential parity evidence JSON showing `cases_tested: 10`, zero mismatches on `clean_kernel`, confirmed drift detection on `drifted_kernel`, and the tested library SHA-256.
