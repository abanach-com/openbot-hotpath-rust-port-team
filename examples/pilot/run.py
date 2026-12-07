#!/usr/bin/env python3
"""Offline pilot exercising OpenBot Hotpath Rust Port gates end-to-end."""

import argparse
import ast
import cProfile
import hashlib
import inspect
import json
import pstats
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PILOT_DIR = Path(__file__).resolve().parent
CRATE_DIR = PILOT_DIR / "rust_kernels"
sys.path.insert(0, str(PILOT_DIR))

from host_app import (  # noqa: E402
    DEFAULT_MIN_FFI_BYTES,
    DualPathTelemetryScorer,
    HotpathError,
    RustKernelBinding,
    lookup_tenant_quota,
    run_mixed_workload,
    score_telemetry_batch,
)

FORBIDDEN_IMPORT_SYMBOL_RE = re.compile(r"^(?:Py[A-Z_]|_?Py[A-Z]|node_api_|napi_|rb_|lua_|zend_)")
FORBIDDEN_CALLBACK_AST_RE = re.compile(r'extern\s+"C"\s+fn\s*\(')


def build_sample_payload(record_count: int) -> bytes:
    """Generate deterministic UTF-8 telemetry records for profiling and benchmarking."""
    services = ("auth-edge", "billing-eu", "ingest-東京", "search-core", "cache-west")
    lines = []
    for idx in range(record_count):
        svc = services[idx % len(services)]
        status = 503 if idx % 17 == 0 else (429 if idx % 11 == 0 else 200)
        latency_us = 180 + (idx * 37) % 12000
        weight = 1.0 + ((idx % 9) * 0.125)
        lines.append(f"{svc}|{status}|{latency_us}|{weight:.3f}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def setup_in_memory_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE tenant_quotas (tenant_id TEXT PRIMARY KEY, quota_limit INTEGER NOT NULL)")
    conn.executemany(
        "INSERT INTO tenant_quotas (tenant_id, quota_limit) VALUES (?, ?)",
        [("tenant-0", 1000), ("tenant-1", 2500), ("tenant-2", 5000)],
    )
    return conn


def profile_hotspots(payload: bytes) -> dict:
    """Mina — CPU Hotspot Profiling & Pure-Candidate Ranking."""
    conn = setup_in_memory_db()
    try:
        profiler = cProfile.Profile()
        profiler.enable()
        run_mixed_workload(conn, payload, iterations=6)
        profiler.disable()
    finally:
        conn.close()

    stats = pstats.Stats(profiler)
    rows = []
    for (filename, _lineno, funcname), (cc, nc, tt, ct, _callers) in stats.stats.items():
        if Path(filename).name == "host_app.py" and funcname in {
            "score_telemetry_batch",
            "_score_record_cpu_work",
            "lookup_tenant_quota",
        }:
            rows.append(
                {
                    "function": funcname,
                    "primitive_calls": cc,
                    "total_calls": nc,
                    "self_seconds": round(tt, 6),
                    "cumulative_seconds": round(ct, 6),
                }
            )
    rows.sort(key=lambda item: item["cumulative_seconds"], reverse=True)
    return {
        "owner": "Mina — Workload Profiler",
        "top_candidates": rows,
        "selected_for_purity_audit": ["score_telemetry_batch", "lookup_tenant_quota"],
    }


def inspect_python_purity(fn) -> dict:
    """Devon — Reject functions holding DB/IO handles or mutating host state (#200)."""
    source = inspect.getsource(fn)
    tree = ast.parse(source)
    func_def = next(node for node in tree.body if isinstance(node, ast.FunctionDef))
    reasons = []
    for arg in func_def.args.args:
        ann = ast.unparse(arg.annotation) if arg.annotation else ""
        if "Connection" in ann or arg.arg in {"conn", "db", "cursor", "session", "socket"}:
            reasons.append(f"parameter '{arg.arg}' carries stateful handle ({ann or 'untyped'})")
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in {"execute", "executemany", "commit", "cursor"}:
            reasons.append(f"calls stateful database method '.{node.attr}()'")
    return {
        "function": fn.__name__,
        "pure": not reasons,
        "verdict": "PASS" if not reasons else "HOLD",
        "reasons": reasons,
    }


def compile_rust_cdylib(target_dir: Path) -> Path:
    """Kael — Build pinned offline Rust cdylib into temporary target directory."""
    cargo = shutil.which("cargo")
    if not cargo:
        raise RuntimeError("cargo is required on PATH to build the Rust pilot")
    cmd = [cargo, "build", "--release", "--locked", "--target-dir", str(target_dir)]
    proc = subprocess.run(cmd, cwd=CRATE_DIR, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"cargo build failed:\n{proc.stderr.strip()}")
    release_dir = target_dir / "release"
    for suffix in (".so", ".dylib", ".dll"):
        candidate = release_dir / f"libhotpath_telemetry_kernels{suffix}"
        if candidate.exists():
            return candidate
        win_candidate = release_dir / f"hotpath_telemetry_kernels{suffix}"
        if win_candidate.exists():
            return win_candidate
    raise RuntimeError(f"compiled cdylib not found under {release_dir}")


def inspect_rust_symbol_purity(lib_path: Path, binding: RustKernelBinding, tiny_payload: bytes) -> dict:
    """Devon — Verify zero Python runtime symbols in .so and detect host callbacks (#201)."""
    nm_bin = shutil.which("nm")
    undefined_symbols = []
    forbidden_imports = []
    nm_checked = False
    if nm_bin:
        proc = subprocess.run([nm_bin, "-u", str(lib_path)], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            nm_checked = True
            for line in proc.stdout.splitlines():
                sym = line.strip().split()[-1] if line.strip() else ""
                if sym:
                    undefined_symbols.append(sym)
                    if FORBIDDEN_IMPORT_SYMBOL_RE.search(sym):
                        forbidden_imports.append(sym)

    rust_src = (CRATE_DIR / "src" / "lib.rs").read_text(encoding="utf-8")
    exported_checks = {}
    for symbol_name in (
        "hotpath_score_batch_clean",
        "hotpath_score_batch_callback_trap",
        "hotpath_score_batch_drifted",
    ):
        sig_match = re.search(rf"pub unsafe extern \"C\" fn {symbol_name}\((.*?)\)\s*->\s*i32", rust_src, re.DOTALL)
        sig_body = sig_match.group(1) if sig_match else ""
        has_callback_param = bool(FORBIDDEN_CALLBACK_AST_RE.search(sig_body))
        runtime_callback_hits = 0
        if symbol_name == "hotpath_score_batch_callback_trap":
            _, runtime_callback_hits = binding.score_with_host_callback(tiny_payload)
        reasons = []
        if has_callback_param:
            reasons.append("C-ABI signature accepts host callback function pointer")
        if runtime_callback_hits > 0:
            reasons.append(f"executed {runtime_callback_hits} callbacks into host Python runtime")
        if forbidden_imports:
            reasons.append(f"links forbidden runtime symbols: {', '.join(forbidden_imports)}")
        exported_checks[symbol_name] = {
            "pure": not reasons,
            "verdict": "PASS" if not reasons else "HOLD",
            "callback_hits": runtime_callback_hits,
            "reasons": reasons,
        }

    sha256 = hashlib.sha256(lib_path.read_bytes()).hexdigest()
    return {
        "owner": "Devon — FFI Purity Auditor",
        "library_sha256": sha256,
        "nm_checked": nm_checked,
        "undefined_symbol_count": len(undefined_symbols),
        "forbidden_runtime_imports": forbidden_imports,
        "exported_symbols": exported_checks,
    }


def _eval_case(fn, payload: bytes) -> tuple[str, object]:
    try:
        return ("ok", fn(payload))
    except HotpathError as exc:
        return ("err", exc.code)


def run_differential_parity(binding: RustKernelBinding) -> dict:
    """Tessa — Differential golden + edge-case equivalence verification (#1883)."""
    cases = [
        ("empty", b""),
        ("golden_small", build_sample_payload(25)),
        ("utf8_multibyte", "api-東京|200|145|1.250\nworker-ümlaut|503|920|2.500\n".encode("utf-8")),
        ("crlf_trailing_newline", b"edge-a|200|10|1.000\r\nedge-b|500|50|3.500\r\n"),
        ("nan_weight", b"svc-a|200|100|NaN\n"),
        ("inf_weight", b"svc-a|200|100|inf\n"),
        ("negative_weight", b"svc-a|200|100|-0.5\n"),
        ("malformed_extra_col", b"svc-a|200|100|1.0|extra\n"),
        ("invalid_utf8", b"svc-\xff|200|100|1.0\n"),
        ("overflow_total_latency", f"svc-a|200|{1 << 63}|1.0\nsvc-b|200|{1 << 63}|1.0\n".encode("utf-8")),
    ]

    clean_mismatches = []
    drifted_mismatches = []
    for name, payload in cases:
        py_res = _eval_case(score_telemetry_batch, payload)
        clean_res = _eval_case(binding.score_clean, payload)
        drifted_res = _eval_case(binding.score_drifted, payload)
        if py_res != clean_res:
            clean_mismatches.append({"case": name, "python": py_res, "rust_clean": clean_res})
        if py_res != drifted_res:
            drifted_mismatches.append({"case": name, "python": py_res, "rust_drifted": drifted_res})

    return {
        "owner": "Tessa — Differential Verifier",
        "cases_tested": len(cases),
        "clean_kernel": {
            "verdict": "PASS" if not clean_mismatches else "HOLD",
            "mismatches": clean_mismatches,
        },
        "drifted_kernel": {
            "verdict": "PASS" if not drifted_mismatches else "HOLD",
            "mismatches": drifted_mismatches,
        },
    }


def _time_ns(fn, payload: bytes, repeats: int) -> dict:
    # Warmup call
    fn(payload)
    samples_ms = []
    for _ in range(repeats):
        start = time.perf_counter_ns()
        fn(payload)
        elapsed_ms = (time.perf_counter_ns() - start) / 1_000_000.0
        samples_ms.append(elapsed_ms)
    samples_ms.sort()
    p50 = statistics.median(samples_ms)
    p95_idx = min(len(samples_ms) - 1, int(0.95 * (len(samples_ms) - 1)))
    p95 = samples_ms[p95_idx]
    return {"p50_ms": round(p50, 4), "p95_ms": round(p95, 4), "samples": len(samples_ms)}


def run_benchmark_gate(binding: RustKernelBinding) -> dict:
    """Juno — Wall-clock speedup on target batch and tiny-input FFI overhead guard."""
    large_payload = build_sample_payload(4000)
    tiny_payload = build_sample_payload(2)

    py_large = _time_ns(score_telemetry_batch, large_payload, repeats=15)
    rust_large = _time_ns(binding.score_clean, large_payload, repeats=15)
    speedup_p50 = round(py_large["p50_ms"] / max(rust_large["p50_ms"], 1e-6), 2)
    speedup_p95 = round(py_large["p95_ms"] / max(rust_large["p95_ms"], 1e-6), 2)

    py_tiny = _time_ns(score_telemetry_batch, tiny_payload, repeats=200)
    rust_tiny = _time_ns(binding.score_clean, tiny_payload, repeats=200)
    tiny_ratio = round(py_tiny["p50_ms"] / max(rust_tiny["p50_ms"], 1e-6), 2)

    target_pass = speedup_p50 >= 2.0 and speedup_p95 >= 2.0
    return {
        "owner": "Juno — Benchmark Gatekeeper",
        "large_batch": {
            "records": 4000,
            "bytes": len(large_payload),
            "python": py_large,
            "rust_clean": rust_large,
            "speedup_p50": speedup_p50,
            "speedup_p95": speedup_p95,
            "verdict": "PASS" if target_pass else "HOLD",
        },
        "tiny_batch": {
            "records": 2,
            "bytes": len(tiny_payload),
            "python": py_tiny,
            "rust_clean": rust_tiny,
            "python_over_rust_p50": tiny_ratio,
            "recommended_min_ffi_bytes": DEFAULT_MIN_FFI_BYTES,
        },
    }


def run_cutover_packaging_check(binding: RustKernelBinding) -> dict:
    """Rowan — Verify dual-path routing threshold and pure-Python rollback toggle."""
    scorer = DualPathTelemetryScorer(binding, min_ffi_bytes=DEFAULT_MIN_FFI_BYTES)
    large_payload = build_sample_payload(200)
    tiny_payload = build_sample_payload(2)

    res_large_rust, path_large_rust = scorer.score(large_payload, use_rust=True)
    res_large_py, path_large_py = scorer.score(large_payload, use_rust=False)
    res_tiny_default, path_tiny_default = scorer.score(tiny_payload, use_rust=True)

    verdict = (
        "PASS"
        if (
            path_large_rust == "rust-ffi"
            and path_large_py == "python-fallback"
            and path_tiny_default == "python-fallback"
            and res_large_rust == res_large_py
            and res_tiny_default == score_telemetry_batch(tiny_payload)
        )
        else "HOLD"
    )
    return {
        "owner": "Rowan — Cutover Packager",
        "min_ffi_bytes": DEFAULT_MIN_FFI_BYTES,
        "large_enabled_path": path_large_rust,
        "large_rollback_path": path_large_py,
        "tiny_guarded_path": path_tiny_default,
        "parity_across_paths": res_large_rust == res_large_py,
        "verdict": verdict,
    }


def evaluate_pilot(gate: str) -> tuple[dict, int]:
    profile_payload = build_sample_payload(1200)
    tiny_payload = build_sample_payload(4)
    with tempfile.TemporaryDirectory(prefix="hotpath-pilot-target-") as tmpdir:
        lib_path = compile_rust_cdylib(Path(tmpdir))
        binding = RustKernelBinding(lib_path)

        profiling = profile_hotspots(profile_payload)
        python_purity = {
            "score_telemetry_batch": inspect_python_purity(score_telemetry_batch),
            "lookup_tenant_quota": inspect_python_purity(lookup_tenant_quota),
        }
        rust_purity = inspect_rust_symbol_purity(lib_path, binding, tiny_payload)
        parity = run_differential_parity(binding)
        bench = run_benchmark_gate(binding)
        packaging = run_cutover_packaging_check(binding)

    decisions = {
        "healthy": (
            "GO"
            if (
                python_purity["score_telemetry_batch"]["pure"]
                and rust_purity["exported_symbols"]["hotpath_score_batch_clean"]["pure"]
                and parity["clean_kernel"]["verdict"] == "PASS"
                and bench["large_batch"]["verdict"] == "PASS"
                and packaging["verdict"] == "PASS"
            )
            else "HOLD"
        ),
        "impure_sqlite": "HOLD" if not python_purity["lookup_tenant_quota"]["pure"] else "GO",
        "host_callback": (
            "HOLD" if not rust_purity["exported_symbols"]["hotpath_score_batch_callback_trap"]["pure"] else "GO"
        ),
        "parity_drift": "HOLD" if parity["drifted_kernel"]["verdict"] == "HOLD" else "GO",
    }

    report = {
        "lead_owner": "Soren — Hotpath Cutover Lead",
        "gate": gate,
        "profiling": profiling,
        "purity": {"python_candidates": python_purity, "rust_binary": rust_purity},
        "differential_parity": parity,
        "benchmark": bench,
        "packaging": packaging,
        "decisions": decisions,
    }

    if gate == "all":
        ok = (
            decisions["healthy"] == "GO"
            and decisions["impure_sqlite"] == "HOLD"
            and decisions["host_callback"] == "HOLD"
            and decisions["parity_drift"] == "HOLD"
        )
        return report, 0 if ok else 1

    key_map = {
        "healthy": "healthy",
        "impure-sqlite": "impure_sqlite",
        "host-callback": "host_callback",
        "parity-drift": "parity_drift",
    }
    selected = decisions[key_map[gate]]
    return report, 0 if selected == "GO" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gate",
        choices=("all", "healthy", "impure-sqlite", "host-callback", "parity-drift"),
        default="all",
        help="Run the full verification matrix (all) or assert a single cutover gate.",
    )
    parser.add_argument("--output", type=Path, help="Optional path to write the JSON evidence report.")
    args = parser.parse_args()

    report, exit_code = evaluate_pilot(args.gate)
    rendered = json.dumps(report, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
