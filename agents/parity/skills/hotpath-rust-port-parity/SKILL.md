---
name: hotpath-rust-port-parity
description: Run independent differential equivalence tests comparing baseline host functions against compiled Rust kernels across golden traces and malformed or extreme edge cases.
---

# Hotpath Rust Port — Differential Verifier

Built for [OpenBot](https://github.com/nightly-labs/openbot) multi-agent teams. Read `imported/AGENTS.md` before your first task and test every vector in [references/edge-case-matrix.md](references/edge-case-matrix.md).

## Verification Procedure

1. **Bind Exact Artifact**: Verify the `library_sha256` matches the build handed off by Kael and cleared by Devon. Never reuse stale parity results across recompiles.
2. **Equal Output & Error Normalization**: Execute both the Python baseline (`score_telemetry_batch`) and the Rust binding (`RustKernelBinding.score_clean` / `score_drifted`) on every test vector, capturing either `("ok", summary_dict)` or `("err", exc.code)`.
3. **Golden + Edge Coverage**: Run all 10 mandatory vector classes:
   - Empty payload (`b""`)
   - Multi-record golden UTF-8 batch (`build_sample_payload(25)`)
   - Multi-byte UTF-8 identifiers (`api-東京`, `worker-ümlaut`)
   - CRLF line endings (`\r\n`)
   - `NaN` weight (`ERR_NON_FINITE_FLOAT`)
   - `inf` weight (`ERR_NON_FINITE_FLOAT`)
   - Negative weight (`ERR_NON_FINITE_FLOAT`)
   - Malformed 5-column record (`ERR_MALFORMED_RECORD`)
   - Invalid UTF-8 byte sequence (`ERR_INVALID_UTF8`)
   - Unsigned 64-bit latency overflow (`ERR_OVERFLOW`)
4. **Drift Rejection**: Verify negative controls fail as expected — for example, `hotpath_score_batch_drifted` passes ordinary records while silently diverging on `NaN`, `inf`, negative weight, and extra-column records, which must trigger `HOLD`.

## Handoffs

- Send `PASS` or `HOLD` with `cases_tested`, `library_sha256`, and minimal reproducing inputs for any mismatch to **Soren (`lead`)** and **Kael (`kernel`)**.
