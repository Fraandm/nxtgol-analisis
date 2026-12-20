"""Bounded synchronous Rayon dispatch. Never replay a started match."""
import ctypes
from functools import lru_cache

from .native_histogram import _load_library

_Claim = ctypes.CFUNCTYPE(ctypes.c_size_t, ctypes.c_void_p)
_Worker = ctypes.CFUNCTYPE(None, ctypes.c_void_p, _Claim)


@lru_cache(maxsize=1)
def _dispatcher():
    try:
        dispatch = _load_library().run_match_batch
    except AttributeError:
        return None
    dispatch.argtypes = (ctypes.c_size_t, _Worker)
    dispatch.restype = ctypes.c_int
    return dispatch


def dispatch(count, visit):
    native = _dispatcher()
    if native is None or not count:
        return False
    failures = []

    @_Worker
    def callback(cursor, claim):
        # One Python entry per Rayon thread preserves thread-local HTTP sessions.
        try:
            while not failures:
                index = claim(cursor)
                if index >= count or not visit(index):
                    return
        except BaseException as exc:
            # Exceptions cannot cross the C boundary. Re-raise after joining.
            failures.append(exc)

    status = native(count, callback)
    if failures:
        raise failures[0]
    if status < 0:
        raise RuntimeError("Falló el procesamiento paralelo de la jornada")
    return status == 1
