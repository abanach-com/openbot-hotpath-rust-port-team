# Bootstrap the Hotpath Rust Port team

Paste the entire prompt below into a setup agent’s chat on your target [OpenBot](https://github.com/nightly-labs/openbot) server and give the agent access to the repository checkout or extracted ZIP. [Motivation: rust-anything](https://github.com/erkamyaman/rust-anything) · [Motivation: fast-anything](https://github.com/EL4CTEO/fast-anything)

```text
Set up the Hotpath Rust Port team in OpenBot (https://github.com/nightly-labs/openbot). Use the repository checkout or extracted ZIP for openbot-import.json and agents/. If you need access, ask for the local path.

1. Read openbot-import.json and verify that it defines these seven agents and exact profile titles:
   - lead — Soren — Hotpath Cutover Lead | Hotpath Scope, Gates, and Cutover Decisions
   - profiler — Mina — Workload Profiler | CPU Hotspot Profiling and Pure-Candidate Ranking
   - purity — Devon — FFI Purity Auditor | Host-Callback Detection and Boundary Purity Audits
   - kernel — Kael — Rust Kernel Engineer | Safe Rust Kernel and C-ABI Binding Implementation
   - parity — Tessa — Differential Verifier | Golden-Trace and Edge-Case Differential Parity
   - bench — Juno — Benchmark Gatekeeper | Wall-Clock, p95 Latency, and FFI Overhead Gates
   - packager — Rowan — Cutover Packager | Dual-Path Fallback Shims, Lockfiles, and CI Packaging

2. Check for an existing team on this server. Reuse an exact verified match. Report any ambiguous matches or conflicting settings to the owner before editing existing objects.

3. Configure each agent profile with its exact manifest name, title, and full description. Confirm each description ends with “Read imported/AGENTS.md before your first task.” Copy the files from agents/<key>/files/ into each agent’s imported/ directory and confirm imported/AGENTS.md contains the complete charter. Install and enable each agent’s declared hotpath-rust-port-<key> skill with its supporting files.

4. Create or reuse the Hotpath Rust Port sidebar section and assign all seven agents to it. Create or reuse the Hotpath Rust Port channel using manifest key hotpath-rust-port, title Targeted Hotpath Rust Porting and Cutover Verification, its exact channel instructions, all seven members, and Soren (lead) as channel lead. Leave routines unconfigured.

5. Verify all four identity elements for every agent, every enabled skill, the sidebar section, channel membership, and Soren’s lead assignment. Report completed steps and any manual step required from the owner. If setup tools are restricted, the owner can import dist/openbot-hotpath-rust-port-team.zip directly via Server settings → Import.

Stop after setup verification. Begin a porting run only on a separate scoped request with a target repository, approved workload fixture, and explicit cutover gates. Soren owns the final GO or HOLD decision. Keep purity audits, differential parity, latency benchmarks, and dual-path rollback independently traceable.
```

[ZIP import and GitHub skill installation](README.md#install-in-openbot) · [Task templates](tasks/) · [Pilot guide](examples/pilot/README.md)
