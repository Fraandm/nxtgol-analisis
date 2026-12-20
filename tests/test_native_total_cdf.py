"""Paridad de distribuciones acumuladas y marcadores con la ruta NumPy."""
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
    def test_older_library_without_scores(self):
        clear = native_histogram._load_score_summary.cache_clear
        clear()
        self.addCleanup(clear)
        with patch.object(native_histogram, "_load_library", return_value=object()):
            self.assertIsNone(native_histogram.score_summary(np.ones((1, 1)), 0, 0))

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
    assert native.score_summary(invalid, 0, 0) is None

from unittest.mock import patch
from sofascore import goal_distribution as gd, native_markets, native_masses
from tests.test_goal_distribution import team
for remaining in (.01, .5, 1.):
    args = (team(14, .42, .29), remaining, *gd._tempo(12), 8)
    with patch.object(native_masses, "compute", return_value=None):
        expected = gd._conditional(*args)
    with patch.object(native, "mass_stepper", side_effect=AssertionError("fallback")):
        actual = gd._conditional(*args)
    np.testing.assert_array_equal(actual.view(np.uint64), expected.view(np.uint64))
assert native_masses.compute(np.array([[1-1e-10]]),np.zeros((1,1)),2.,np.ones(1),0,goals=True) is None
for shape in [(1,1), (1,7), (8,1), (3,4), (43,38), (75,101)]:
    for x in (rng.random(shape), np.ones(shape), rng.integers(0, 4, shape).astype(float)):
        x /= x.sum()
        for home, away in [(0,0), (2,3), (6,5), (9,10)]:
            matrix, indices = native.score_summary(x, home, away)
            expected = np.zeros((7,7))
            i,j = np.indices(shape)
            np.add.at(expected, (np.minimum(i+home,6), np.minimum(j+away,6)), x)
            np.testing.assert_array_equal(matrix, expected)
            np.testing.assert_array_equal(indices, np.argsort(-x.ravel(), kind="stable")[:8])
            args = (x, {"home": home, "away": away}, (0.5, 2.5, 6.5))
            actual = gd.markets(*args)
            assert native_markets.compute(x, home, away, args[2]) is not None
            with patch.object(native, "score_summary", return_value=None), patch.object(native_markets, "compute", return_value=None):
                assert actual == gd.markets(*args)
for value in (np.nan, np.inf, -np.inf):
    assert native.score_summary(np.array([[value]]), 0, 0) is None
for offset in (-1, 0.5):
    assert native.score_summary(np.ones((1,1)), offset, 0) is None
    assert native.score_summary(np.ones((1,1)), 0, offset) is None
""", str(target)], check=True, cwd=root)
