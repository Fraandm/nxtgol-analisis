use crate::event_masses::pairwise_sum;

const MAX_CELLS: usize = 8192;
const BASE_MARKETS: usize = 8;

fn sum_rows(
    joint: &[f64],
    columns: usize,
    scratch: &mut Vec<f64>,
    bounds: impl Fn(usize) -> (usize, usize),
) -> f64 {
    // Gather each mask in NumPy's row-major selection order before reducing it.
    scratch.clear();
    for (i, row) in joint.chunks_exact(columns).enumerate() {
        let (start, end) = bounds(i);
        scratch.extend_from_slice(&row[start..end]);
    }
    0.0 + pairwise_sum(scratch)
}

/// # Safety
/// Inputs must point to rows * columns and line_count f64 values. The output
/// must have BASE_MARKETS + line_count f64 values and be disjoint from both inputs.
#[no_mangle]
pub unsafe extern "C" fn market_sums(
    joint: *const f64,
    rows: usize,
    columns: usize,
    home: i32,
    away: i32,
    lines: *const f64,
    line_count: usize,
    output: *mut f64,
) -> bool {
    let Some(size) = rows.checked_mul(columns) else {
        return false;
    };
    let Some(output_size) = BASE_MARKETS.checked_add(line_count) else {
        return false;
    };
    if !(1..=MAX_CELLS).contains(&size)
        || joint.is_null()
        || lines.is_null()
        || output.is_null()
        || output_size > isize::MAX as usize / std::mem::size_of::<f64>()
    {
        return false;
    }
    let joint = std::slice::from_raw_parts(joint, size);
    let lines = std::slice::from_raw_parts(lines, line_count);
    let output = std::slice::from_raw_parts_mut(output, output_size);
    let home = i64::from(home);
    let away = i64::from(away);
    let col = |index: i64| index.clamp(0, columns as i64) as usize;
    let split = |i: usize| home + i as i64 - away;
    let single = |index| (col(index), col(index + 1));

    let mut scratch = Vec::with_capacity(size);
    let mut sum =
        |bounds: &dyn Fn(usize) -> (usize, usize)| sum_rows(joint, columns, &mut scratch, bounds);
    output[0] = sum(&|i| (0, col(split(i))));
    output[1] = sum(&|i| single(split(i)));
    output[2] = sum(&|i| (col(split(i) + 1), columns));
    output[3] = sum(&|i| single(split(i) - 1));
    output[4] = sum(&|i| single(split(i) + 1));
    output[5] = sum(&|i| {
        let start = col(1 - away);
        (start, if home + i as i64 > 0 { columns } else { start })
    });
    output[6] = sum(&|_| single(-away));
    output[7] = if (0..rows as i64).contains(&-home) {
        let start = (-home) as usize * columns;
        0.0 + pairwise_sum(&joint[start..start + columns])
    } else {
        0.0
    };
    for (&line, over) in lines.iter().zip(&mut output[BASE_MARKETS..]) {
        let first_total = line.floor() as i64;
        *over = if line.is_nan() {
            0.0
        } else {
            sum(&|i| {
                let start = first_total.saturating_sub(home + i as i64 + away - 1);
                (col(start), columns)
            })
        };
    }
    true
}
