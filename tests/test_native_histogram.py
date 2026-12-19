"""Compara todo el resultado serializable de los caminos NumPy y Rust."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sofascore.native_histogram import LIBRARY


@unittest.skipUnless(shutil.which("rustc"), "Rust no instalado")
class NativeHistogramTests(unittest.TestCase):
    def test_all_fields_and_limits(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / LIBRARY
            subprocess.run(["rustc", "--crate-type=cdylib", "--edition=2021", "-O",
                            "sofascore/histogram.rs", "-o", str(target)], check=True, cwd=root)
            # El proceso secundario libera el archivo DLL antes de borrar el directorio.
            subprocess.run([sys.executable, "-c", """
import numpy as np
import sys
from unittest.mock import patch
from sofascore import native_histogram as native
from sofascore.simulation import _histogram
native.__file__ = sys.argv[1]
assert native.load_counter()
rng = np.random.default_rng(123)
for values in [np.array([],dtype=np.int64), np.array([-2**63, -1, 0, 1, 10, 2**63-1]),
               rng.poisson(4,10000), rng.integers(-15,75,20000)]:
    for limit,step in [(0,1),(5,2),(12,1),(30,2),(30,3),(13,19)]:
        assert native.count(values, limit//step+1, step) is not None
        result = _histogram(values, limit, step)
        with patch.object(native, "load_counter", return_value=None):
            assert result == _histogram(values, limit, step)
assert native.count(np.arange(20)[::2], 4, 2) is None
""", str(target)], check=True, cwd=root)
