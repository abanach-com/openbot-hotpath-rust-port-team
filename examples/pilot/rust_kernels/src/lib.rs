use std::slice;
use std::str;

#[repr(C)]
pub struct BatchSummary {
    pub record_count: u64,
    pub error_count: u64,
    pub total_latency_us: u64,
    pub max_latency_us: u64,
    pub digest: u64,
    pub weighted_score_x1000: u64,
}

const ERR_OK: i32 = 0;
const ERR_NULL_PTR: i32 = 1;
const ERR_INVALID_UTF8: i32 = 2;
const ERR_MALFORMED_RECORD: i32 = 3;
const ERR_NON_FINITE_FLOAT: i32 = 4;
const ERR_OVERFLOW: i32 = 5;

const FNV_OFFSET_BASIS: u64 = 0xcbf2_9ce4_8422_2325;
const FNV_PRIME: u64 = 0x0100_0000_01b3;

#[inline]
fn fnv1a_bytes(mut acc: u64, bytes: &[u8]) -> u64 {
    for &b in bytes {
        acc ^= u64::from(b);
        acc = acc.wrapping_mul(FNV_PRIME);
    }
    acc
}

#[inline]
fn score_record_cpu_work(service: &[u8], status: u32, latency_us: u64, weight_milli: u64) -> u64 {
    let mut h = fnv1a_bytes(FNV_OFFSET_BASIS, service);
    h ^= u64::from(status);
    h = h.wrapping_mul(FNV_PRIME);
    // Deterministic 24-round integer mixing to mirror heavy CPU telemetry hashing.
    for round in 0u64..24 {
        h ^= latency_us.wrapping_add(round.wrapping_mul(0x9e37_79b9_7f4a_7c15));
        h = h.rotate_left(13).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        h ^= weight_milli.wrapping_add(round);
    }
    h
}

fn parse_and_score_inner(
    bytes: &[u8],
    allow_drifted_edge_cases: bool,
    host_score_cb: Option<extern "C" fn(u32, u64, f64) -> f64>,
) -> Result<BatchSummary, i32> {
    let text = str::from_utf8(bytes).map_err(|_| ERR_INVALID_UTF8)?;
    let mut summary = BatchSummary {
        record_count: 0,
        error_count: 0,
        total_latency_us: 0,
        max_latency_us: 0,
        digest: FNV_OFFSET_BASIS,
        weighted_score_x1000: 0,
    };

    if text.is_empty() {
        return Ok(summary);
    }

    for raw_line in text.split('\n') {
        let line = raw_line.strip_suffix('\r').unwrap_or(raw_line);
        if line.is_empty() {
            continue;
        }
        let mut parts = line.split('|');
        let service = parts.next().ok_or(ERR_MALFORMED_RECORD)?;
        let status_str = parts.next().ok_or(ERR_MALFORMED_RECORD)?;
        let latency_str = parts.next().ok_or(ERR_MALFORMED_RECORD)?;
        let weight_str = parts.next().ok_or(ERR_MALFORMED_RECORD)?;
        if parts.next().is_some() && !allow_drifted_edge_cases {
            return Err(ERR_MALFORMED_RECORD);
        }
        if service.is_empty() {
            return Err(ERR_MALFORMED_RECORD);
        }

        let status: u32 = status_str.parse().map_err(|_| ERR_MALFORMED_RECORD)?;
        let latency_us: u64 = latency_str.parse().map_err(|_| ERR_MALFORMED_RECORD)?;
        let weight: f64 = match weight_str.parse::<f64>() {
            Ok(v) if v.is_finite() && v >= 0.0 => v,
            Ok(_) => {
                if allow_drifted_edge_cases {
                    0.0
                } else {
                    return Err(ERR_NON_FINITE_FLOAT);
                }
            }
            Err(_) => return Err(ERR_MALFORMED_RECORD),
        };

        let weight_milli_f = (weight * 1000.0).round();
        if !weight_milli_f.is_finite() || weight_milli_f < 0.0 || weight_milli_f > (u64::MAX as f64)
        {
            return Err(ERR_NON_FINITE_FLOAT);
        }
        let weight_milli = weight_milli_f as u64;

        let contribution = if let Some(cb) = host_score_cb {
            // Negative test for fast-anything#201: kernel still delegates scoring back to host runtime.
            let host_val = cb(status, latency_us, weight);
            if !host_val.is_finite() || host_val < 0.0 {
                return Err(ERR_NON_FINITE_FLOAT);
            }
            host_val.round() as u64
        } else {
            let penalty_num = if status >= 500 { 2u64 } else { 1u64 };
            let scaled = latency_us
                .checked_mul(weight_milli)
                .and_then(|v| v.checked_mul(penalty_num))
                .ok_or(ERR_OVERFLOW)?;
            scaled / 1000
        };

        let record_hash = score_record_cpu_work(service.as_bytes(), status, latency_us, weight_milli);

        summary.record_count += 1;
        if status >= 500 {
            summary.error_count += 1;
        }
        summary.total_latency_us = summary
            .total_latency_us
            .checked_add(latency_us)
            .ok_or(ERR_OVERFLOW)?;
        if latency_us > summary.max_latency_us {
            summary.max_latency_us = latency_us;
        }
        summary.digest ^= record_hash;
        summary.digest = summary.digest.wrapping_mul(FNV_PRIME);
        summary.weighted_score_x1000 = summary
            .weighted_score_x1000
            .checked_add(contribution)
            .ok_or(ERR_OVERFLOW)?;
    }

    Ok(summary)
}

#[no_mangle]
pub unsafe extern "C" fn hotpath_score_batch_clean(
    input_ptr: *const u8,
    input_len: usize,
    out: *mut BatchSummary,
) -> i32 {
    if out.is_null() || (input_len > 0 && input_ptr.is_null()) {
        return ERR_NULL_PTR;
    }
    let bytes = if input_len == 0 {
        &[]
    } else {
        slice::from_raw_parts(input_ptr, input_len)
    };
    match parse_and_score_inner(bytes, false, None) {
        Ok(summary) => {
            *out = summary;
            ERR_OK
        }
        Err(code) => code,
    }
}

#[no_mangle]
pub unsafe extern "C" fn hotpath_score_batch_callback_trap(
    input_ptr: *const u8,
    input_len: usize,
    host_score_cb: Option<extern "C" fn(u32, u64, f64) -> f64>,
    out: *mut BatchSummary,
) -> i32 {
    if out.is_null() || (input_len > 0 && input_ptr.is_null()) || host_score_cb.is_none() {
        return ERR_NULL_PTR;
    }
    let bytes = if input_len == 0 {
        &[]
    } else {
        slice::from_raw_parts(input_ptr, input_len)
    };
    match parse_and_score_inner(bytes, false, host_score_cb) {
        Ok(summary) => {
            *out = summary;
            ERR_OK
        }
        Err(code) => code,
    }
}

#[no_mangle]
pub unsafe extern "C" fn hotpath_score_batch_drifted(
    input_ptr: *const u8,
    input_len: usize,
    out: *mut BatchSummary,
) -> i32 {
    if out.is_null() || (input_len > 0 && input_ptr.is_null()) {
        return ERR_NULL_PTR;
    }
    let bytes = if input_len == 0 {
        &[]
    } else {
        slice::from_raw_parts(input_ptr, input_len)
    };
    match parse_and_score_inner(bytes, true, None) {
        Ok(summary) => {
            *out = summary;
            ERR_OK
        }
        Err(code) => code,
    }
}
