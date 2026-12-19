//! One pass, no sample-sized allocation. Called through ctypes with native i64.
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
