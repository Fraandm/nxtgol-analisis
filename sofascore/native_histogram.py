"""Biblioteca opcional junto al paquete. No buscar DLL en el directorio actual."""
import ctypes
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np


LIBRARY = "histogram" + (".dll" if sys.platform == "win32" else ".dylib" if sys.platform == "darwin" else ".so")


@lru_cache(maxsize=1)
def load_counter():
    try:
        fn = ctypes.CDLL(str(Path(__file__).resolve().with_name(LIBRARY))).count_histogram
    except (OSError, AttributeError):
        return None
    fn.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t)
    fn.restype = ctypes.c_bool
    return fn


def count(array, bins, step):
    if (array.ndim != 1 or array.dtype != np.int64 or not array.flags.c_contiguous
            or not array.flags.aligned or not 0 < step < 2**31 or bins < 1):
        return None
    counter = load_counter()
    if counter is None:
        return None
    counts = np.zeros(bins, dtype=np.int64)
    if counter(array.ctypes.data, array.size, step, counts.ctypes.data, bins):
        return counts
    return None
