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
from sofascore import simulation
from sofascore.simulation import _adaptive_histogram, _histogram, _histogram_limit
from tests.test_simulation import ANALYSIS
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

assert native._load_adaptive_counter()
for values in [
    *(rng.poisson(25, size).astype(np.int32) for size in [1, 2, 201, 401, 50000]),
    np.array([5] * 199 + [8, 20], dtype=np.int32),
    np.array([0, 1023], dtype=np.int32),
]:
    for minimum, maximum, step in [(6, 12, 1), (1, 60, 1), (2, 81, 2), (2, 33, 3)]:
        percentile, _ = native.adaptive_count(values, maximum//step+1, step)
        assert percentile == np.percentile(values, 99.5)
        assert _adaptive_histogram(values, minimum, maximum, step) == _histogram(
            values, _histogram_limit(values, minimum, maximum, step), step
        )

for values in [
    np.array([], dtype=np.int32), np.array([-1, 0, 5], dtype=np.int32),
    np.array([0, 2000], dtype=np.int32), np.arange(200, dtype=np.int32)[::2],
    np.arange(200, dtype=np.int64),
]:
    assert native.adaptive_count(values, 41, 2) is None
    assert _adaptive_histogram(values, 34, 80, 2) == _histogram(
        values, _histogram_limit(values, 34, 80, 2), 2
    )

for size in (1, 4096, 9216, 36864):
    mass = rng.random(size)
    expected = mass.copy()
    ratio = rng.random(size)
    advance = native.mass_stepper(mass, ratio)
    assert advance is not None
    for k in range(90):
        factor = (k + 7.3) / (k + 1)
        expected *= ratio
        expected *= factor
        advance(factor)
    np.testing.assert_array_equal(mass.view(np.uint64), expected.view(np.uint64))
assert native.mass_stepper(mass[:-1], mass[1:]) is None
assert native.mass_stepper(mass[::2], ratio[::2]) is None
assert native.mass_stepper(mass, ratio[:-1]) is None
mass.flags.writeable = False
assert native.mass_stepper(mass, ratio) is None

simulated = simulation.run_simulation(ANALYSIS, iterations=20000, seed=123)
actual = simulation._summarize(simulated)
with patch.object(native, "mass_stepper", return_value=None), \\
     patch.object(native, "score_summary", return_value=None), \\
     patch.object(native, "_load_total_cdf", return_value=None), \\
     patch.object(native, "_load_adaptive_counter", return_value=None), \\
     patch.object(native, "load_counter", return_value=None):
    expected = simulation._summarize(simulated)
for summary in (actual, expected):
    del summary["meta"]["generated_at"]
assert actual == expected
""", str(target)], check=True, cwd=root)
