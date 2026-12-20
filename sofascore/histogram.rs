//! Histograms without sample-sized allocations. Called through ctypes.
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
