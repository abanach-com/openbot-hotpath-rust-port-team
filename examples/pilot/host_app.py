"""Reference Python telemetry workload and dual-path C-ABI cutover shim."""

import ctypes
import math
import os
import sqlite3
from pathlib import Path

FNV_OFFSET_BASIS = 0xCBF29CE484222325
FNV_PRIME = 0x0100000001B3
MASK64 = (1 << 64) - 1

ERR_OK = 0
ERR_NULL_PTR = 1
ERR_INVALID_UTF8 = 2
ERR_MALFORMED_RECORD = 3
ERR_NON_FINITE_FLOAT = 4
ERR_OVERFLOW = 5

DEFAULT_MIN_FFI_BYTES = 1024


class BatchSummary(ctypes.Structure):
    """C-ABI summary struct matching rust_kernels/src/lib.rs."""

    _fields_ = [
        ("record_count", ctypes.c_uint64),
        ("error_count", ctypes.c_uint64),
        ("total_latency_us", ctypes.c_uint64),
        ("max_latency_us", ctypes.c_uint64),
        ("digest", ctypes.c_uint64),
        ("weighted_score_x1000", ctypes.c_uint64),
    ]


HOST_SCORE_CB = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_uint32, ctypes.c_uint64, ctypes.c_double)


class HotpathError(ValueError):
    """Deterministic error carrying the cross-runtime status code."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _fnv1a_bytes(acc: int, data: bytes) -> int:
    for byte in data:
        acc = ((acc ^ byte) * FNV_PRIME) & MASK64
    return acc


def _rotl64(value: int, bits: int) -> int:
    return ((value << bits) | (value >> (64 - bits))) & MASK64


def _score_record_cpu_work(service: bytes, status: int, latency_us: int, weight_milli: int) -> int:
    acc = _fnv1a_bytes(FNV_OFFSET_BASIS, service)
    acc = ((acc ^ status) * FNV_PRIME) & MASK64
    for round_idx in range(24):
        acc ^= (latency_us + round_idx * 0x9E3779B97F4A7C15) & MASK64
        acc = (_rotl64(acc, 13) * 0xBF58476D1CE4E5B9) & MASK64
        acc ^= (weight_milli + round_idx) & MASK64
    return acc


def score_telemetry_batch(payload: bytes) -> dict:
    """Pure CPU-bound Python baseline for structured telemetry scoring."""
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HotpathError(ERR_INVALID_UTF8, "invalid UTF-8 payload") from exc

    record_count = 0
    error_count = 0
    total_latency_us = 0
    max_latency_us = 0
    digest = FNV_OFFSET_BASIS
    weighted_score_x1000 = 0

    if not text:
        return {
            "record_count": 0,
            "error_count": 0,
            "total_latency_us": 0,
            "max_latency_us": 0,
            "digest": digest,
            "weighted_score_x1000": 0,
        }

    for raw_line in text.split("\n"):
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        if not line:
            continue
        parts = line.split("|")
        if len(parts) != 4:
            raise HotpathError(ERR_MALFORMED_RECORD, "expected four pipe-delimited fields")
        service, status_str, latency_str, weight_str = parts
        if not service:
            raise HotpathError(ERR_MALFORMED_RECORD, "empty service name")

        try:
            status = int(status_str, 10)
            latency_us = int(latency_str, 10)
        except ValueError as exc:
            raise HotpathError(ERR_MALFORMED_RECORD, "invalid integer field") from exc

        if status < 0 or status > 0xFFFFFFFF or latency_us < 0 or latency_us > MASK64:
            raise HotpathError(ERR_MALFORMED_RECORD, "integer field out of unsigned bounds")

        try:
            weight = float(weight_str)
        except ValueError as exc:
            raise HotpathError(ERR_MALFORMED_RECORD, "invalid float weight") from exc

        if not math.isfinite(weight) or weight < 0.0:
            raise HotpathError(ERR_NON_FINITE_FLOAT, "weight must be finite and non-negative")

        # Match Rust's f64::round (ties away from zero) cleanly for non-negative values.
        weight_milli_f = math.floor(weight * 1000.0 + 0.5)
        if not math.isfinite(weight_milli_f) or weight_milli_f > MASK64:
            raise HotpathError(ERR_NON_FINITE_FLOAT, "scaled weight overflows u64")
        weight_milli = int(weight_milli_f)

        penalty_num = 2 if status >= 500 else 1
        contribution = (latency_us * weight_milli * penalty_num) // 1000
        if contribution > MASK64:
            raise HotpathError(ERR_OVERFLOW, "weighted contribution overflows u64")

        record_hash = _score_record_cpu_work(service.encode("utf-8"), status, latency_us, weight_milli)
        record_count += 1
        if status >= 500:
            error_count += 1
        total_latency_us += latency_us
        if total_latency_us > MASK64:
            raise HotpathError(ERR_OVERFLOW, "total latency overflows u64")
        if latency_us > max_latency_us:
            max_latency_us = latency_us
        digest = ((digest ^ record_hash) * FNV_PRIME) & MASK64
        weighted_score_x1000 += contribution
        if weighted_score_x1000 > MASK64:
            raise HotpathError(ERR_OVERFLOW, "weighted score overflows u64")

    return {
        "record_count": record_count,
        "error_count": error_count,
        "total_latency_us": total_latency_us,
        "max_latency_us": max_latency_us,
        "digest": digest,
        "weighted_score_x1000": weighted_score_x1000,
    }


def lookup_tenant_quota(conn: sqlite3.Connection, tenant_id: str) -> int:
    """Intentional stateful helper taking an open sqlite3.Connection (fast-anything#200)."""
    row = conn.execute("SELECT quota_limit FROM tenant_quotas WHERE tenant_id = ?", (tenant_id,)).fetchone()
    return int(row[0]) if row else 0


def run_mixed_workload(conn: sqlite3.Connection, payload: bytes, iterations: int = 8) -> dict:
    """Exercise both the pure CPU hotspot and the impure SQLite lookup helper."""
    last_summary = {}
    quota_total = 0
    for idx in range(iterations):
        last_summary = score_telemetry_batch(payload)
        quota_total += lookup_tenant_quota(conn, f"tenant-{idx % 3}")
    return {"summary": last_summary, "quota_total": quota_total}


class RustKernelBinding:
    """Thin ctypes loader for the compiled hotpath_telemetry_kernels shared library."""

    def __init__(self, library_path: Path):
        self.library_path = Path(library_path)
        self.lib = ctypes.CDLL(str(self.library_path))

        self.lib.hotpath_score_batch_clean.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            ctypes.POINTER(BatchSummary),
        ]
        self.lib.hotpath_score_batch_clean.restype = ctypes.c_int32

        self.lib.hotpath_score_batch_drifted.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            ctypes.POINTER(BatchSummary),
        ]
        self.lib.hotpath_score_batch_drifted.restype = ctypes.c_int32

        self.lib.hotpath_score_batch_callback_trap.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_size_t,
            HOST_SCORE_CB,
            ctypes.POINTER(BatchSummary),
        ]
        self.lib.hotpath_score_batch_callback_trap.restype = ctypes.c_int32

    def _call_summary_fn(self, fn, payload: bytes) -> dict:
        out = BatchSummary()
        if payload:
            buf = (ctypes.c_uint8 * len(payload)).from_buffer_copy(payload)
            ptr = ctypes.cast(buf, ctypes.POINTER(ctypes.c_uint8))
        else:
            ptr = ctypes.POINTER(ctypes.c_uint8)()
        code = fn(ptr, len(payload), ctypes.byref(out))
        if code != ERR_OK:
            raise HotpathError(code, f"rust kernel returned error code {code}")
        return {
            "record_count": out.record_count,
            "error_count": out.error_count,
            "total_latency_us": out.total_latency_us,
            "max_latency_us": out.max_latency_us,
            "digest": out.digest,
            "weighted_score_x1000": out.weighted_score_x1000,
        }

    def score_clean(self, payload: bytes) -> dict:
        return self._call_summary_fn(self.lib.hotpath_score_batch_clean, payload)

    def score_drifted(self, payload: bytes) -> dict:
        return self._call_summary_fn(self.lib.hotpath_score_batch_drifted, payload)

    def score_with_host_callback(self, payload: bytes) -> tuple[dict, int]:
        callback_hits = 0

        @HOST_SCORE_CB
        def _python_callback(status: int, latency_us: int, weight: float) -> float:
            nonlocal callback_hits
            callback_hits += 1
            penalty = 2.0 if status >= 500 else 1.0
            return round(weight * 1000.0) * latency_us * penalty / 1000.0

        out = BatchSummary()
        if payload:
            buf = (ctypes.c_uint8 * len(payload)).from_buffer_copy(payload)
            ptr = ctypes.cast(buf, ctypes.POINTER(ctypes.c_uint8))
        else:
            ptr = ctypes.POINTER(ctypes.c_uint8)()
        code = self.lib.hotpath_score_batch_callback_trap(ptr, len(payload), _python_callback, ctypes.byref(out))
        if code != ERR_OK:
            raise HotpathError(code, f"rust callback trap returned error code {code}")
        return (
            {
                "record_count": out.record_count,
                "error_count": out.error_count,
                "total_latency_us": out.total_latency_us,
                "max_latency_us": out.max_latency_us,
                "digest": out.digest,
                "weighted_score_x1000": out.weighted_score_x1000,
            },
            callback_hits,
        )


class DualPathTelemetryScorer:
    """Feature-flagged and threshold-guarded dual-path cutover shim (Rowan)."""

    def __init__(self, binding: RustKernelBinding | None, min_ffi_bytes: int = DEFAULT_MIN_FFI_BYTES):
        self.binding = binding
        self.min_ffi_bytes = min_ffi_bytes

    def score(self, payload: bytes, use_rust: bool | None = None) -> tuple[dict, str]:
        if use_rust is None:
            use_rust = os.environ.get("HOTPATH_USE_RUST", "1") == "1"
        if use_rust and self.binding is not None and len(payload) >= self.min_ffi_bytes:
            return self.binding.score_clean(payload), "rust-ffi"
        return score_telemetry_batch(payload), "python-fallback"
