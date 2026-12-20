use std::{mem::MaybeUninit, slice};

// Keep the inner loops contiguous. When processing the second team, write
// the sum alongside each result instead of re-reading all seven rows.
#[inline]
fn write_row(
    out: &mut [MaybeUninit<i32>],
    prior: &[i32],
    n: usize,
    row: usize,
    value: impl Fn(usize) -> i32,
) {
    let (team, totals) = out.split_at_mut(7 * n);
    let range = row * n..(row + 1) * n;
    let dest = &mut team[range.clone()];
    if prior.is_empty() {
        for (i, cell) in dest.iter_mut().enumerate() {
            cell.write(value(i));
        }
    } else {
        let other = &prior[range.clone()];
        let sums = &mut totals[range];
        for i in 0..n {
            let x = value(i);
            dest[i].write(x);
            sums[i].write(x.wrapping_add(other[i]));
        }
    }
}

/// # Safety
/// Inputs point to six aligned i64 arrays of n values and seven offsets.
/// Previous is null or 7*n i32 values. The disjoint output holds 7*n
/// i32 values for the first team or 14*n when previous is provided.
#[no_mangle]
pub unsafe extern "C" fn aggregate_sample_stats(
    inputs: *const *const i64,
    offsets: *const i64,
    n: usize,
    previous: *const i32,
    output: *mut i32,
) -> bool {
    if inputs.is_null()
        || offsets.is_null()
        || output.is_null()
        || n == 0
        || n > isize::MAX as usize / 56
    {
        return false;
    }
    let pointers = slice::from_raw_parts(inputs, 6);
    if pointers.iter().any(|p| p.is_null()) {
        return false;
    }
    let offsets = slice::from_raw_parts(offsets, 7);
    let prior = if previous.is_null() {
        &[][..]
    } else {
        slice::from_raw_parts(previous, 7 * n)
    };
    let out = slice::from_raw_parts_mut(output.cast::<MaybeUninit<i32>>(), 7 * n + prior.len());
    for row in 0..6 {
        let input = slice::from_raw_parts(pointers[row], n);
        write_row(out, prior, n, row, |i| {
            input[i].wrapping_add(offsets[row]) as i32
        });
    }
    let target = slice::from_raw_parts(pointers[1], n);
    let goals = slice::from_raw_parts(pointers[2], n);
    write_row(out, prior, n, 6, |i| {
        offsets[6].wrapping_add(target[i]).wrapping_sub(goals[i]) as i32
    });
    true
}
