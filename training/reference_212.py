"""Load the published simulation and its own dependencies without changing the checkout."""
import importlib
import subprocess
import sys
import tempfile
import types
from contextlib import contextmanager
from pathlib import Path


REF = "87d3fe16d8373b57aa28e156a5a237263152bfc5"
ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def reference():
    namespace = "_nxtgol_reference_212"
    if namespace in sys.modules:
        raise RuntimeError("La referencia ya está cargada")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for file in ("simulation.py", "neural.py", "gbm.py", "basic_rates.py", "normalize.py",
                     "exceptions.py", "regions.py", "models/neural_model.npz"):
            path = root / file
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(subprocess.check_output(
                ["git", "show", f"{REF}:sofascore/{file}"], cwd=ROOT))
        package = types.ModuleType(namespace)
        package.__path__ = [directory]
        sys.modules[namespace] = package
        try:
            yield importlib.import_module(namespace + ".simulation")
        finally:
            for key in tuple(sys.modules):
                if key == namespace or key.startswith(namespace + "."):
                    del sys.modules[key]
