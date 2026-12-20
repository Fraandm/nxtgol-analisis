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
from sofascore import simulation, native_masses, native_stats, count_distribution as cd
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

# Compare the whole event loop to a separate NumPy run, including the
# pairwise reduction boundaries and the rounding-sensitive stopping rule.
for width in (1, 7, 8, 24, 127, 128, 129, 192, 1536, 8192):
    for r in (None, 3.7):
        mean = rng.uniform(.1, 4., (4, width))
        weights = np.full(width, 1 / width)
        common = np.array([.1, .35, .25, .3])
        args = mean, r, weights, common, 6
        with patch.object(native_masses, "compute", return_value=None):
            reference = cd.masses(*args)
        ratio = mean if r is None else mean / (mean + r)
        initial = (np.exp(-mean) if r is None else np.exp(-r * np.log1p(mean/r))) * weights
        saved = initial.copy()
        result = native_masses.compute(initial, ratio, r, common, 6)
        assert result is not None
        np.testing.assert_array_equal(result.view(np.uint64), reference.view(np.uint64))
        np.testing.assert_array_equal(initial, saved)
assert native_masses.compute(np.array([[1-1e-7]]), np.zeros((1,1)), None, np.ones(1), 0) is None
assert native_masses.compute(initial, ratio[:, ::-1], r, common, 6) is None

draws = tuple(np.array([0, 2**31, -1, 7], dtype=np.int64) for _ in range(6))
offsets = (1,2,3,4,5,6,7)
first = native_stats.aggregate(draws, offsets)
assert first is not None and first.shape == (7,4)
second = native_stats.aggregate(draws, offsets, first)
np.testing.assert_array_equal(second[7:], first + first)
assert native_stats.aggregate(draws, offsets, first[:, ::-1]) is None
assert native_stats.aggregate(draws[:-1] + (draws[0].astype(np.int32),), offsets) is None

for actual in (None, dict(status="live", minute=60, score="2-1",
                          home=dict(shots=7, shots_on_target=3, saves=4, cards=1),
                          away=dict(shots=9, shots_on_target=5, saves=1, corners=3))):
    analysis = dict(ANALYSIS, actual=actual)
    fast = simulation.run_simulation(analysis, iterations=50000, seed=84)
    with patch.object(native_stats, "aggregate", return_value=None):
        slow = simulation.run_simulation(analysis, iterations=50000, seed=84)
    assert list(fast.samples) == list(slow.samples) and len(fast.samples) == 21
    for key, values in fast.samples.items():
        assert values.dtype == np.int32
        np.testing.assert_array_equal(values, slow.samples[key])
    assert np.shares_memory(fast.samples["away_goals"].base, fast.samples["total_goals"])

simulated = simulation.run_simulation(ANALYSIS, iterations=20000, seed=123)
actual = simulation._summarize(simulated)
with patch.object(native_masses, "compute", return_value=None), \\
     patch.object(native, "mass_stepper", return_value=None), \\
     patch.object(native, "score_summary", return_value=None), \\
     patch.object(native, "_load_total_cdf", return_value=None), \\
     patch.object(native, "_load_adaptive_counter", return_value=None), \\
     patch.object(native, "load_counter", return_value=None):
    expected = simulation._summarize(simulated)
for summary in (actual, expected):
    del summary["meta"]["generated_at"]
assert actual == expected
""", str(target)], check=True, cwd=root)
