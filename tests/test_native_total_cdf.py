"""Comprueba la CDF nativa de totales y su contrato de entrada."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from sofascore import count_distribution, native_histogram

from sofascore.native_histogram import LIBRARY


class TotalCDFFallbackTests(unittest.TestCase):
    def test_missing_or_older_library(self):
        joint = np.random.default_rng(42).random((43, 38))
        i, j = np.indices(joint.shape)
        expected = np.cumsum(np.bincount((i+j).ravel(), weights=joint.ravel()))
        clear = native_histogram._load_total_cdf.cache_clear
        self.addCleanup(clear)
        for library in (None, object()):
            clear()
            with patch.object(native_histogram, "_load_library", return_value=library):
                self.assertIsNone(native_histogram.total_cdf(joint))
                np.testing.assert_array_equal(count_distribution._total_cdf(joint), expected)


@unittest.skipUnless(shutil.which("rustc"), "Rust no instalado")
class NativeTotalCDFTests(unittest.TestCase):
    def test_total_cdf(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / LIBRARY
            subprocess.run(["rustc", "--crate-type=cdylib", "--edition=2021", "-O",
                            "sofascore/histogram.rs", "-o", str(target)], check=True, cwd=root)
            subprocess.run([sys.executable, "-c", """
import numpy as np
import sys
from sofascore import native_histogram as native
native.__file__ = sys.argv[1]
rng = np.random.default_rng(123)
for shape in [(1, 1), (1, 8), (9, 1), (3, 7), (10, 10), (138, 118)]:
    joint = rng.random(shape)
    i, j = np.indices(shape)
    expected = np.cumsum(np.bincount((i+j).ravel(), weights=joint.ravel()))
    result = native.total_cdf(joint)
    assert result is not None
    np.testing.assert_array_equal(result, expected)
for invalid in [None, [], np.array(1.0), np.ones(4), np.ones((2, 2, 2)),
                np.empty((0, 2)), np.empty((2, 0)), np.ones((2, 2), dtype=np.float32),
                np.ones((2, 2), dtype=np.int64), np.ones((4, 4))[::2, ::2],
                np.asfortranarray(np.ones((3, 4))),
                np.ndarray((2, 2), dtype=np.float64, buffer=bytearray(33), offset=1)]:
    assert native.total_cdf(invalid) is None
""", str(target)], check=True, cwd=root)
