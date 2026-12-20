"""Optional native reductions for markets derived from a joint score matrix."""

import ctypes
from functools import lru_cache

import numpy as np

from .native_histogram import _load_library


@lru_cache(maxsize=1)
def _load_market_sums():
    try:
        fn = _load_library().market_sums
    except AttributeError:
        return None
    fn.argtypes = (
        ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.c_void_p,
    )
    fn.restype = ctypes.c_bool
    return fn


def compute(joint, home, away, lines):
    """Return raw market probabilities, or None to use the NumPy reductions."""
    if (type(joint) is not np.ndarray or joint.dtype != np.float64
            or joint.ndim != 2 or not 0 < joint.size <= 8192
            or not joint.flags.c_contiguous or not joint.flags.aligned):
        return None
    if any(type(score) not in (int, np.int32, np.int64)
           or not -(2**31) <= score < 2**31 for score in (home, away)):
        return None
    if type(lines) not in (list, tuple) or any(
        type(line) not in (int, float, np.int32, np.int64, np.float64)
        or (isinstance(line, (int, np.integer)) and not -(2**53) <= line <= 2**53)
        for line in lines
    ):
        return None
    calculate = _load_market_sums()
    if calculate is None:
        return None
    thresholds = np.asarray(lines, dtype=np.float64)
    output = np.zeros(8 + thresholds.size, dtype=np.float64)
    if calculate(
        joint.ctypes.data, *joint.shape, int(home), int(away),
        thresholds.ctypes.data, thresholds.size, output.ctypes.data,
    ):
        return output
    return None
