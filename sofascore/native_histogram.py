"""Biblioteca opcional junto al paquete. No buscar DLL en el directorio actual."""
import ctypes
import math
import operator
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np


LIBRARY = "histogram" + (".dll" if sys.platform == "win32" else ".dylib" if sys.platform == "darwin" else ".so")


@lru_cache(maxsize=1)
def _load_library():
    try:
        return ctypes.CDLL(str(Path(__file__).resolve().with_name(LIBRARY)))
    except OSError:
        return None


@lru_cache(maxsize=1)
def load_counter():
    try:
        fn = _load_library().count_histogram
    except AttributeError:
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


@lru_cache(maxsize=1)
def _load_mass_step():
    try:
        fn = _load_library().mass_step
    except AttributeError:
        return None
    fn.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_double)
    fn.restype = None
    return fn


def mass_stepper(mass, ratio):
    """Bind two disjoint buffers for exclusive use without forced resizing."""
    for array in (mass, ratio):
        if (type(array) is not np.ndarray or array.dtype != np.float64
                or not array.flags.c_contiguous or not array.flags.aligned):
            return None
    if not mass.size or mass.shape != ratio.shape or not mass.flags.writeable:
        return None

    mass_ptr, ratio_ptr = mass.ctypes.data, ratio.ctypes.data
    if abs(mass_ptr - ratio_ptr) < mass.nbytes:
        return None
    advance = _load_mass_step()
    if advance is None:
        return None

    # Keep each exported buffer alive alongside its cached pointer.
    mass_address, ratio_address = ctypes.c_void_p(mass_ptr), ctypes.c_void_p(ratio_ptr)
    mass_address.buffer = memoryview(mass)
    ratio_address.buffer = memoryview(ratio)
    size = mass.size

    def step(factor):
        advance(mass_address, ratio_address, size, factor)

    return step


@lru_cache(maxsize=1)
def _load_total_cdf():
    try:
        fn = _load_library().total_cdf
    except AttributeError:
        return None
    fn.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p)
    fn.restype = ctypes.c_bool
    return fn


def total_cdf(joint):
    if (not isinstance(joint, np.ndarray) or joint.ndim != 2 or not joint.size or joint.dtype != np.float64
            or not joint.flags.c_contiguous or not joint.flags.aligned):
        return None
    calculate = _load_total_cdf()
    if calculate is None:
        return None
    rows, cols = joint.shape
    totals = np.zeros(rows + cols - 1, dtype=np.float64)
    if calculate(joint.ctypes.data, rows, cols, totals.ctypes.data):
        return totals
    return None


@lru_cache(maxsize=1)
def _load_score_summary():
    try:
        fn = _load_library().score_summary
    except AttributeError:
        return None
    fn.argtypes = (
        ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p,
    )
    fn.restype = ctypes.c_bool
    return fn


def score_summary(joint, home, away):
    if (not isinstance(joint, np.ndarray) or joint.ndim != 2 or not joint.size or joint.dtype != np.float64
            or not joint.flags.c_contiguous or not joint.flags.aligned):
        return None
    try:
        home, away = operator.index(home), operator.index(away)
    except TypeError:
        return None
    if home < 0 or away < 0:
        return None
    calculate = _load_score_summary()
    if calculate is None:
        return None
    rows, cols = joint.shape
    matrix = np.zeros((7, 7), dtype=np.float64)
    indices = np.zeros(min(joint.size, 8), dtype=np.uintp)
    if calculate(joint.ctypes.data, rows, cols, min(home, 6), min(away, 6),
                 matrix.ctypes.data, indices.ctypes.data):
        return matrix, indices
    return None


@lru_cache(maxsize=1)
def _load_adaptive_counter():
    try:
        fn = _load_library().adaptive_histogram_i32
    except AttributeError:
        return None
    fn.argtypes = (
        ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
    )
    fn.restype = ctypes.c_bool
    return fn


def adaptive_count(array, bins, step):
    if (array.ndim != 1 or array.dtype != np.int32 or not array.flags.c_contiguous
            or not array.flags.aligned or not array.size or not 0 < step < 2**31
            or bins < 1):
        return None
    counter = _load_adaptive_counter()
    if counter is None:
        return None
    counts = np.zeros(bins, dtype=np.int64)
    bracket = (ctypes.c_int32 * 2)()
    rank = (array.size - 1) * 0.995
    lower_rank = math.floor(rank)
    if not counter(array.ctypes.data, array.size, lower_rank, math.ceil(rank), step,
                   counts.ctypes.data, bins, ctypes.addressof(bracket)):
        return None
    lower, upper = bracket
    fraction = rank - lower_rank
    # NumPy interpolates from the nearer endpoint for numerical stability.
    delta = upper - lower
    percentile = (lower + delta * fraction if fraction < 0.5
                  else upper - delta * (1 - fraction))
    return percentile, counts
