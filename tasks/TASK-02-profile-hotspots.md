# Profile workloads and rank pure CPU candidates

**Owner** Mina — Workload Profiler (`profiler`)

## Inputs

- Target workload entrypoint (for example `run_mixed_workload` in [host_app.py](../examples/pilot/host_app.py)) and representative batch sizes.
- Pilot profiling harness (`profile_hotspots` in [run.py](../examples/pilot/run.py)) and [the pilot README](../examples/pilot/README.md).

## Run

1. Run `cProfile` / `pstats` over the representative mixed workload (such as 6 iterations on a 1,200-record payload in `profile_hotspots`) so CPU-heavy loops and stateful helpers appear side by side.
2. Record `primitive_calls`, `total_calls`, `self_seconds`, and `cumulative_seconds` for every top frame (`score_telemetry_batch`, `_score_record_cpu_work`, `lookup_tenant_quota`).
3. Classify each candidate as **pure CPU** or **stateful / I/O-bound** before recommending it for porting; explicitly flag database or socket callers (such as `lookup_tenant_quota`) so they are blocked or refactored out of the kernel boundary.
4. Capture the input byte-size distribution (large batches vs tiny calls) so Juno and Rowan can guard FFI marshaling overhead.
5. Hand the ranked shortlist to Soren (`lead`) via [the cutover gate](TASK-01-cutover-gate.md) and to Devon for [purity auditing](TASK-03-audit-ffi-purity.md).

## Acceptance criteria

- Every ranked candidate includes deterministic call counts, `self_seconds`, and `cumulative_seconds`.
- Pure CPU candidates (`score_telemetry_batch`) are clearly separated from stateful helpers (`lookup_tenant_quota`).
- No unprofiled function or I/O-bound helper is recommended as a Rust kernel target.

## Deliverable

A ranked hotspot shortlist with profiling metrics, pure vs stateful classification, and payload-size range sent to Soren and Devon.
