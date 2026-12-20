use std::sync::atomic::{AtomicUsize, Ordering};

type Claim = unsafe extern "C" fn(*const AtomicUsize) -> usize;
type Worker = extern "C" fn(*const AtomicUsize, Claim);

unsafe extern "C" fn claim(cursor: *const AtomicUsize) -> usize {
    (*cursor).fetch_add(1, Ordering::Relaxed)
}

/// # Safety
/// Worker and claim may only be used synchronously. The cursor must be
/// passed unchanged to claim and never retained beyond the worker call.
/// Zero means no work started, so only then may the caller retry.
#[no_mangle]
pub unsafe extern "C" fn run_match_batch(count: usize, worker: Option<Worker>) -> i32 {
    let Some(worker) = worker else { return 0 };
    if !(1..=5000).contains(&count) {
        return 0;
    }
    std::panic::catch_unwind(|| {
        let Ok(pool) = rayon::ThreadPoolBuilder::new()
            .num_threads(count.min(3))
            .thread_name(|i| format!("jornada-{i}"))
            .build()
        else {
            return 0;
        };
        let cursor = AtomicUsize::new(0);
        pool.broadcast(|_| worker(&cursor, claim));
        1
    })
    .unwrap_or(-1)
}
