"""Optional native recurrence for conditional event probabilities."""

import ctypes
import math
import operator
from functools import lru_cache

import numpy as np

from .native_histogram import _load_library


_MAX_EVENTS = 2048
_MAX_ROW_WIDTH = 8192
_MAX_ROWS = 512


@lru_cache(maxsize=1)
def _load_event_masses():
    try:
        fn = _load_library().event_masses
    except AttributeError:
        return None
    fn.argtypes = (
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.c_size_t, ctypes.c_double,
        ctypes.c_bool, ctypes.c_size_t, ctypes.c_void_p,
    )
    fn.restype = ctypes.c_size_t
    return fn


def compute(mass, ratio, r, common, limit):
    """Return the completed PMF, or preserve the inputs for the NumPy path."""
    for array in (mass, ratio, common):
        if (type(array) is not np.ndarray or array.dtype != np.float64
                or not array.flags.c_contiguous or not array.flags.aligned):
            return None
    if mass.ndim == 0 or mass.shape != ratio.shape or common.shape != (mass.shape[0],):
        return None
    rows = mass.shape[0]
    if not 0 < rows <= _MAX_ROWS:
        return None
    width = mass.size // rows
    # Large reductions may be partitioned by NumPy's iterator buffer.
    if not 0 < width <= _MAX_ROW_WIDTH:
        return None
    if r is not None and (
        type(r) not in (int, float, np.float64) or not math.isfinite(r) or r <= 0
    ):
        return None
    try:
        limit = operator.index(limit)
    except TypeError:
        return None
    if not 0 <= limit < _MAX_EVENTS:
        return None
    calculate = _load_event_masses()
    if calculate is None:
        return None
    working = mass.copy()
    columns = np.zeros((_MAX_EVENTS, rows), dtype=np.float64)
    count = calculate(
        working.ctypes.data, ratio.ctypes.data, common.ctypes.data, rows, width,
        0.0 if r is None else r, r is None, limit, columns.ctypes.data,
    )
    if 0 < count <= _MAX_EVENTS:
        return np.ascontiguousarray(columns[:count].T)
    return None
