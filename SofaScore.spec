# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = []
binaries = []
hiddenimports = []
from pathlib import Path
import sys
import shutil
import subprocess

if Path('sofascore/models/ensemble.json').is_file():
    datas.append(('sofascore/models/ensemble.json', 'sofascore/models'))

# Builds without the Rust toolchain retain the NumPy implementation.
if shutil.which("rustc"):
    native = Path(workpath) / ("histogram" + (".dll" if sys.platform == "win32" else ".dylib" if sys.platform == "darwin" else ".so"))
    native.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("cargo"):
        target = Path(workpath).resolve().parent / "native-target"
        subprocess.run(["cargo", "build", "--locked", "--release", "--manifest-path",
                        "native/Cargo.toml", "--target-dir", str(target)], check=True)
        library = native.name if sys.platform == "win32" else "lib" + native.name
        shutil.copyfile(target / "release" / library, native)
    else:
        subprocess.run(["rustc", "--crate-type=cdylib", "--edition=2021", "-O",
                        "sofascore/histogram.rs", "-o", str(native)], check=True)
    binaries.append((str(native.resolve()), 'sofascore'))

# Python 3.15 con GIL guarda la DLL de compatibilidad abi3t fuera de la
# carpeta principal. El módulo nativo de curl_cffi la importa en Windows.
if sys.platform == "win32":
    compat = Path(sys.base_prefix) / "abi3t-compat" / "python3t.dll"
    if compat.is_file():
        binaries.append((str(compat), "."))

_model_path = Path('sofascore/models/neural_model.npz')
if _model_path.exists():
    datas.append((str(_model_path), 'sofascore/models'))
datas.append(('sofascore/models/experimental_national.json', 'sofascore/models'))
datas.append(('sofascore/models/volume_20261217.json', 'sofascore/models'))
datas.append(('sofascore/models/cup_20261217.json', 'sofascore/models'))
datas.append(('sofascore/models/continental_20261217.json', 'sofascore/models'))
datas.append(('sofascore/models/local_totals_20261217.npz', 'sofascore/models'))
datas.append(('sofascore/models/discipline_20261217.json', 'sofascore/models'))
datas.append(('sofascore/models/keeper_20261217.json', 'sofascore/models'))
datas.append(('sofascore/models/score_only_20261217.json', 'sofascore/models'))
datas.append(('sofascore/models/score_counts_20261217.json', 'sofascore/models'))
datas.append(('sofascore/models/experimental_strength_20261216.json', 'sofascore/models'))
_web_ui = Path('sofascore/web_ui')
if _web_ui.exists():
    datas.append((str(_web_ui), 'sofascore/web_ui'))
_metrics_path = Path('training/metrics.json')
if _metrics_path.exists():
    datas.append((str(_metrics_path), 'training'))
tmp_ret = collect_all('curl_cffi')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('tzdata')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
hiddenimports += [
    'sofascore.gui',
    'sofascore.charts',
    'sofascore.live_desk',
    'sofascore.journal_window',
    'sofascore.preview_window',
    'sofascore.explorer_window',
    'sofascore.storage',
    'sofascore.settings',
    'sofascore.upcoming',
]


a = Analysis(
    ['launcher.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='SofaScoreEngine',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
