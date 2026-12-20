"""Optional native aggregation of simulated team statistics."""
import ctypes
import operator
from functools import lru_cache

import numpy as np

from .native_histogram import _load_library


@lru_cache(maxsize=1)
def _load_aggregate():
    try:
        fn = _load_library().aggregate_sample_stats
    except AttributeError:
        return None
    fn.argtypes = (ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_int64),
                   ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p)
    fn.restype = ctypes.c_bool
    return fn


def aggregate(arrays, offsets, previous=None):
    if not isinstance(arrays, tuple) or len(arrays) != 6 or not isinstance(offsets, tuple) or len(offsets) != 7:
        return None
    if any(type(a) is not np.ndarray or a.ndim != 1 or a.dtype != np.int64
           or not a.flags.c_contiguous or not a.flags.aligned for a in arrays):
        return None
    n = arrays[0].size
    if not n or any(a.size != n for a in arrays):
        return None
    if previous is not None and (type(previous) is not np.ndarray or previous.dtype != np.int32
                                 or previous.shape != (7, n) or not previous.flags.c_contiguous
                                 or not previous.flags.aligned):
        return None
    try:
        offsets = tuple(operator.index(value) for value in offsets)
        if any(value < -(1 << 63) or value >= (1 << 63) for value in offsets):
            return None
    except TypeError:
        return None
    fn = _load_aggregate()
    if fn is None:
        return None
    result = np.empty((7 if previous is None else 14, n), dtype=np.int32)
    pointers = (ctypes.c_void_p * 6)(*(a.ctypes.data for a in arrays))
    values = (ctypes.c_int64 * 7)(*offsets)
    if fn(pointers, values, n, None if previous is None else previous.ctypes.data, result.ctypes.data):
        return result
    return None
