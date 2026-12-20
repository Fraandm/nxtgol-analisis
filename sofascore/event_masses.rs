const MAX_EVENTS: usize = 2048;
const COVERAGE: f64 = 1.0 - 1e-7;

// Match the order of NumPy's float64 contiguous pairwise reduction.
pub(crate) fn pairwise_sum(values: &[f64]) -> f64 {
    if values.len() < 8 {
        return values.iter().fold(-0.0, |sum, value| sum + value);
    }
    if values.len() > 128 {
        let midpoint = (values.len() / 2) & !7;
        let (left, right) = values.split_at(midpoint);
        return pairwise_sum(left) + pairwise_sum(right);
    }
    let mut sums: [f64; 8] = values[..8].try_into().unwrap();
    let mut chunks = values[8..].chunks_exact(8);
    for chunk in &mut chunks {
        for (sum, value) in sums.iter_mut().zip(chunk) {
            *sum += value;
        }
    }
    let mut sum =
        ((sums[0] + sums[1]) + (sums[2] + sums[3])) + ((sums[4] + sums[5]) + (sums[6] + sums[7]));
    for value in chunks.remainder() {
        sum += value;
    }
    sum
}

/// # Safety
/// Buffers must be valid for rows * width, rows, and MAX_EVENTS * rows
/// elements respectively. Writable buffers must be disjoint from all others.
#[no_mangle]
pub unsafe extern "C" fn event_masses(
    mass: *mut f64,
    ratio: *const f64,
    common: *const f64,
    rows: usize,
    width: usize,
    dispersion: f64,
    poisson: bool,
    limit: usize,
    output: *mut f64,
) -> usize {
    recurrence(
        mass, ratio, common, rows, width, dispersion, poisson, limit, output, MAX_EVENTS, COVERAGE,
    )
}

/// # Safety
/// Same buffers as event_masses, except output holds 256 * rows entries.
#[no_mangle]
pub unsafe extern "C" fn goal_masses(
    mass: *mut f64,
    ratio: *const f64,
    common: *const f64,
    rows: usize,
    width: usize,
    dispersion: f64,
    output: *mut f64,
) -> usize {
    recurrence(
        mass,
        ratio,
        common,
        rows,
        width,
        dispersion,
        false,
        0,
        output,
        256,
        1.0 - 1e-10,
    )
}

unsafe fn recurrence(
    mass: *mut f64,
    ratio: *const f64,
    common: *const f64,
    rows: usize,
    width: usize,
    dispersion: f64,
    poisson: bool,
    limit: usize,
    output: *mut f64,
    capacity: usize,
    coverage: f64,
) -> usize {
    if mass.is_null()
        || ratio.is_null()
        || common.is_null()
        || output.is_null()
        || !(1..=512).contains(&rows)
        || !(1..=8192).contains(&width)
        || limit >= capacity
        || (!poisson && (!dispersion.is_finite() || dispersion <= 0.0))
    {
        return 0;
    }
    let mass = std::slice::from_raw_parts_mut(mass, rows * width);
    let ratio = std::slice::from_raw_parts(ratio, rows * width);
    let common = std::slice::from_raw_parts(common, rows);
    let output = std::slice::from_raw_parts_mut(output, capacity * rows);
    if mass
        .iter()
        .chain(ratio)
        .chain(common)
        .any(|&x| !x.is_finite() || x < 0.0)
    {
        return 0;
    }

    let mut covered = 0.0;
    for (k, column) in output.chunks_exact_mut(rows).enumerate() {
        let mut weighted = 0.0;
        for ((values, weight), value) in mass.chunks_exact(width).zip(common).zip(column) {
            *value = 0.0 + pairwise_sum(values);
            weighted += weight * *value;
        }
        covered += weighted;
        if !covered.is_finite() {
            return 0;
        }
        if k >= limit {
            // BLAS may sum products in another order. Defer close decisions.
            if (covered - coverage).abs() < 1e-12 {
                return 0;
            }
            if covered >= coverage {
                return k + 1;
            }
        }
        let numerator = if poisson { 1.0 } else { dispersion + k as f64 };
        let factor = numerator / (k + 1) as f64;
        for (value, multiplier) in mass.iter_mut().zip(ratio) {
            *value = (*value * multiplier) * factor;
        }
    }
    0
}
