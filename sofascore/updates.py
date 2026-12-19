"""Actualizaciones de escritorio firmadas. La instalación ocurre tras salir de Tauri."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
from contextlib import closing
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import __version__
from .settings import config_dir
from .update_key import PUBLIC_KEY

REPO = "Fraandm/sofascore-analisis"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
PORTABLE = "NxtGol.exe"
MANIFEST = "nxtgol-update.json"


def number(version):
    if not re.fullmatch(r"(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2}", version):
        raise ValueError("version")
    return tuple(map(int, version.split(".")))


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()


def request(url):
    return urlopen(Request(url, headers={"User-Agent": f"NxtGolDesktop/{__version__}"}), timeout=20)


def read_json(url):
    with request(url) as response:
        data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ValueError("size")
        return json.loads(data)


def verify(document, version):
    if number(version) <= number(__version__):
        raise ValueError("downgrade")
    payload = document["payload"]
    message = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    Ed25519PublicKey.from_public_bytes(PUBLIC_KEY).verify(bytes.fromhex(document["signature"]), message)
    if payload["product"] != "com.fraandm.sofascore" or payload["version"] != version:
        raise ValueError("product/version")
    files = payload["files"]
    if set(files) != {PORTABLE, f"NxtGol-Setup-{version}.exe"} or not all(
        re.fullmatch("[a-f0-9]{64}", value) for value in files.values()
    ):
        raise ValueError("files")
    return files


def artifact(target, version):
    import winreg
    key = (r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
           r"\{AAD5B64A-F955-4C41-B9E2-C7C6121B090D}_is1")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as handle:
            location = winreg.QueryValueEx(handle, "InstallLocation")[0]
        if (location and target.parent == Path(location)
                and target.name.casefold() in {PORTABLE.casefold(), "sofascore.exe"}):
            return f"NxtGol-Setup-{version}.exe"
    except FileNotFoundError:
        pass
    return PORTABLE


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data.encode())
    os.replace(f.name, path)


def download(url, dest, expected):
    if dest.is_file() and digest(dest) == expected:
        return
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        with request(url) as response, temp.open("wb") as out:
            for chunk in iter(lambda: response.read(1024 * 512), b""):
                if out.tell() + len(chunk) > 256 * 1024 * 1024:
                    raise ValueError("size")
                out.write(chunk)
        if digest(temp) != expected:
            raise ValueError("hash")
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)


class Updater:
    def __init__(self, target, marker):
        self.target = target
        self.marker = marker
        self.lock = threading.Lock()
        self.status = dict(state="idle", message="Pendiente de comprobar.")
        self.next_check = 0

    def start(self):
        self.check()
        def repeat():
            while self.status["state"] != "ready":
                time.sleep(6 * 3600)
                self.check()
        threading.Thread(target=repeat, daemon=True).start()

    def check(self):
        with self.lock:
            if self.status["state"] not in ("checking", "downloading", "ready") and time.monotonic() >= self.next_check:
                self.status = dict(state="checking", message="Buscando versiones en GitHub…")
                self.next_check = time.monotonic() + 30
                threading.Thread(target=self.run, daemon=True).start()
            return self.status

    def run(self):
        try:
            release = read_json(LATEST)
            tag = release["tag_name"]
            if release["draft"] or release["prerelease"] or not tag.startswith("v"):
                raise ValueError("release")
            version = tag[1:]
            if number(version) <= number(__version__):
                self.status = dict(state="current", message="Tienes la última versión estable.")
                return
            base = f"https://github.com/{REPO}/releases/download/{tag}/"
            doc = read_json(base + MANIFEST)
            files = verify(doc, version)
            name = artifact(self.target, version)
            folder = config_dir() / "updates" / version
            folder.mkdir(parents=True, exist_ok=True)
            self.status = dict(state="downloading", message=f"Descargando v{version}…")
            download(base + name, folder / name, files[name])
            atomic(folder / MANIFEST, json.dumps(doc))
            atomic(self.marker, version + "|" + digest(self.target))
            failed = (folder / "failed").exists()
            msg = "Falló la instalación anterior. Se reintentará" if failed else f"v{version} verificada. Se instalará"
            self.status = dict(state="ready", message=msg + " al cerrar NxtGol.")
        except Exception:
            self.status = dict(state="error", message="No se pudo obtener o verificar la actualización. Se reintentará automáticamente.")


def backup(root, folder):
    folder.mkdir(parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(dir=folder))
    db = root / "history.db"
    if db.exists():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as src, \
                closing(sqlite3.connect(dest / db.name)) as out:
            src.backup(out)
    prefs = root / "settings.json"
    if prefs.exists():
        shutil.copy2(prefs, dest / prefs.name)


def install(target, ticket):
    version, original = ticket.split("|")
    number(version)
    root = config_dir()
    folder = root / "updates" / version
    failed = folder / "failed"
    try:
        files = verify(json.loads((folder / MANIFEST).read_bytes()), version)
        name = artifact(target, version)
        source = folder / name
        if digest(source) != files[name] or digest(target) != original:
            raise ValueError("hash")
        backup(root, folder / "backups")
        if name == PORTABLE:
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
                temp = Path(f.name)
            try:
                shutil.copyfile(source, temp)
                if digest(temp) != files[name]:
                    raise ValueError("copy")
                for attempt in range(30):
                    try:
                        os.replace(temp, target)
                        break
                    except PermissionError:
                        if attempt == 29:
                            raise
                        time.sleep(1)
            finally:
                temp.unlink(missing_ok=True)
        else:
            subprocess.run([str(source), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                            "/NOCLOSEAPPLICATIONS", f"/DIR={target.parent}"], check=True)
            if digest(target) != files[PORTABLE]:
                raise ValueError("installation")
        failed.unlink(missing_ok=True)
        source.unlink(missing_ok=True)
        return 0
    except Exception:
        failed.touch()
        return 1
