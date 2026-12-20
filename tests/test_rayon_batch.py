import threading
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from sofascore import workspace


class BatchIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cargo"), "Cargo no instalado")
    def test_rayon_workers(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(["cargo", "build", "--locked", "--release", "--manifest-path",
                            "native/Cargo.toml", "--target-dir", directory], cwd=root, check=True)
            subprocess.run([sys.executable, "-c", """
import ctypes, sys, threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from sofascore import native_batch, native_histogram, workspace
lib = ('' if sys.platform == 'win32' else 'lib') + native_histogram.LIBRARY
dll = ctypes.CDLL(str(Path(sys.argv[1]) / 'release' / lib))
native_batch._load_library = lambda: dll
assert native_batch._dispatcher()
local = threading.local()
barrier = threading.Barrier(3, timeout=5)
visits = []
sessions = []
stop = threading.Event()
def simulate(mid, **kwargs):
    if not hasattr(local, 'session'):
        local.session = object()
        sessions.append(local.session)
        barrier.wait()
    visits.append(mid)
    if mid == 7:
        raise ValueError("individual")
    return {'card': {'id':mid}}
service = SimpleNamespace(simulate=simulate, analysis_cached=lambda _: {})
progress = Mock()
ids = list(range(1, 60))
result = workspace.batch(service, ids, progress, stop)
assert sorted(visits) == ids and len(sessions) == 3
assert result['errors'] == {7:'individual'} and len(result['items']) == len(ids)-1
assert [call.args[0] for call in progress.call_args_list] == ids
visits.clear()
def cancel(mid, **kwargs):
    visits.append(mid)
    stop.set()
    return {'card': {'id':mid}}
service.simulate = cancel
result = workspace.batch(service, ids, progress, stop)
assert result['cancelled'] and 1 <= len(visits) <= 3
def fail(index):
    raise RuntimeError('dispatch')
try:
    native_batch.dispatch(6, fail)
except RuntimeError as exc:
    assert str(exc) == 'dispatch'
else:
    raise AssertionError('callback failure swallowed')
""", directory], cwd=root, check=True, timeout=30)

    def test_match_identity_progress_and_isolated_errors(self):
        def simulate(mid, *, iterations, seed):
            self.assertEqual((iterations, seed), (2000, 42))
            if mid == 20:
                raise ValueError("sin datos")
            return {"card": {"id": mid}}

        service = SimpleNamespace(simulate=Mock(side_effect=simulate), analysis_cached=Mock(return_value={}))
        report = Mock()
        ids = workspace.match_ids({"ids": [30, 20, 10, 30]})
        self.assertEqual(ids, [30, 20, 10])
        result = workspace.batch(service, ids, report, threading.Event())
        self.assertEqual(result["items"], {30: {"id": 30}, 10: {"id": 10}})
        self.assertEqual(result["errors"], {20: "sin datos"})
        self.assertFalse(result["cancelled"])
        self.assertEqual([c.args[:2] for c in report.call_args_list], [(1, 3), (2, 3), (3, 3)])

    def test_pre_cancelled_batch_does_not_simulate(self):
        stop = threading.Event()
        stop.set()
        service = SimpleNamespace(simulate=Mock(), analysis_cached=Mock())
        result = workspace.batch(service, [1, 2], Mock(), stop)
        self.assertEqual(result, {"items": {}, "errors": {}, "cancelled": True})
        service.simulate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
