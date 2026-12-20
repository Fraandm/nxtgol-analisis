//! Native distribution and sample kernels called through ctypes.
mod event_masses;
mod market_sums;
#[cfg(feature = "parallel")]
mod batch;
mod sample_stats;

/// Advance one step of the mass recurrence with two rounded products.
///
/// # Safety
/// The caller owns disjoint aligned buffers of length n. Neither buffer may
/// be accessed concurrently while this call runs.
#[no_mangle]
pub unsafe extern "C" fn mass_step(mass: *mut f64, ratio: *const f64, n: usize, factor: f64) {
    let mass = std::slice::from_raw_parts_mut(mass, n);
    let ratio = std::slice::from_raw_parts(ratio, n);
    for (value, &ratio) in mass.iter_mut().zip(ratio) {
        *value = (*value * ratio) * factor;
    }
}

/// # Safety
/// Input and output are disjoint, aligned arrays of length n and bins.
/// Output must be zero-initialized. The caller owns both buffers.
#[no_mangle]
pub unsafe extern "C" fn count_histogram(
    values: *const i64, n: usize, step: usize, result: *mut i64, bins: usize
) -> bool {
    if step == 0 || bins == 0 || values.is_null() || result.is_null() {
        return false;
    }
    let src = std::slice::from_raw_parts(values, n);
    let dst = std::slice::from_raw_parts_mut(result, bins);
    macro_rules! count {
        ($stride:expr) => {
            for &value in src {
                let index = (value.max(0) as u64 / $stride).min((bins - 1) as u64);
                dst[index as usize] += 1;
            }
        }
    }
    match step {
        1 => count!(1),
        2 => count!(2),
        _ => count!(step as u64),
    }
    true
}

/// Accumulate goal totals in the same order as a row-major weighted bincount.
///
/// # Safety
/// The caller owns disjoint aligned buffers of lengths rows * cols and
/// rows + cols - 1. The output must be zero-initialized.
#[no_mangle]
pub unsafe extern "C" fn total_cdf(
    joint: *const f64, rows: usize, cols: usize, result: *mut f64,
) -> bool {
    if rows == 0 || cols == 0 || joint.is_null() || result.is_null() {
        return false;
    }

    let src = std::slice::from_raw_parts(joint, rows * cols);
    let dst = std::slice::from_raw_parts_mut(result, rows + cols - 1);
    for (i, row) in src.chunks_exact(cols).enumerate() {
        for (total, &weight) in dst[i..i + cols].iter_mut().zip(row) {
            *total += weight;
        }
    }
    let mut cumulative = dst[0];
    for total in &mut dst[1..] {
        cumulative += *total;
        *total = cumulative;
    }
    true
}

/// Accumulate presented scores and retain the eight highest-weight cells.
///
/// # Safety
/// The caller owns disjoint aligned buffers of lengths rows * cols, 49, and
/// min(rows * cols, 8). The matrix must be zero-initialized.
#[no_mangle]
pub unsafe extern "C" fn score_summary(
    joint: *const f64, rows: usize, cols: usize, home: usize, away: usize,
    matrix: *mut f64, indices: *mut usize,
) -> bool {
    if rows == 0 || cols == 0 || joint.is_null() || matrix.is_null() || indices.is_null() {
        return false;
    }
    let src = std::slice::from_raw_parts(joint, rows * cols);
    let scores = std::slice::from_raw_parts_mut(matrix, 49);
    let top = std::slice::from_raw_parts_mut(indices, src.len().min(8));
    let mut occupied = 0;
    for (i, row) in src.chunks_exact(cols).enumerate() {
        let matrix_row = i.saturating_add(home).min(6) * 7;
        for (j, &weight) in row.iter().enumerate() {
            if !weight.is_finite() {
                return false;
            }
            scores[matrix_row + j.saturating_add(away).min(6)] += weight;

            let mut rank = occupied;
            while rank > 0 && weight > src[top[rank - 1]] {
                rank -= 1;
            }
            if rank < top.len() {
                let end = occupied.min(top.len() - 1);
                top.copy_within(rank..end, rank + 1);
                top[rank] = i * cols + j;
                occupied = (occupied + 1).min(top.len());
            }
        }
    }
    true
}

/// Count integer frequencies and find both values bracketing the percentile.
/// Values outside the frequency table are handled by the caller's fallback.
///
/// # Safety
/// The caller owns disjoint aligned buffers of lengths n, bins and 2.
/// Output counts must be zero-initialized, and both ranks must be below n.
#[no_mangle]
pub unsafe extern "C" fn adaptive_histogram_i32(
    values: *const i32,
    n: usize,
    lower_rank: usize,
    upper_rank: usize,
    step: usize,
    result: *mut i64,
    bins: usize,
    bracket: *mut i32,
) -> bool {
    if step == 0 || bins == 0 || lower_rank > upper_rank || upper_rank >= n
        || values.is_null() || result.is_null() || bracket.is_null()
    {
        return false;
    }
    let mut frequencies = [0usize; 1024];
    for &value in std::slice::from_raw_parts(values, n) {
        let Some(frequency) = frequencies.get_mut(value as usize) else {
            return false;
        };
        *frequency += 1;
    }
    let dst = std::slice::from_raw_parts_mut(result, bins);
    let bounds = std::slice::from_raw_parts_mut(bracket, 2);
    let mut cumulative = 0;
    for (value, &frequency) in frequencies.iter().enumerate() {
        if frequency == 0 {
            continue;
        }
        let next = cumulative + frequency;
        if cumulative <= lower_rank && lower_rank < next {
            bounds[0] = value as i32;
        }
        if cumulative <= upper_rank && upper_rank < next {
            bounds[1] = value as i32;
        }
        dst[(value / step).min(bins - 1)] += frequency as i64;
        cumulative = next;
        if cumulative == n {
            break;
        }
    }
    true
}
