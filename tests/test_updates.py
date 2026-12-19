import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sofascore import updates as u
from tools.sign_release import sign


class UpdatesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.target = self.root / "app.exe"
        self.target.write_bytes(b"old")
        self.marker = self.root / "ready.update"
        self.portable = self.root / u.PORTABLE
        self.portable.write_bytes(b"new")
        self.version = "9.10.0"
        self.folder = self.root / "updates" / self.version
        self.setup = self.root / "dist-installer" / "NxtGol-Setup-9.10.0.exe"
        self.setup.parent.mkdir()
        self.setup.write_bytes(b"installer")
        self.key = Ed25519PrivateKey.generate()
        self.doc = sign(self.key, self.root, self.version)
        self.release = dict(tag_name="v9.10.0", draft=False, prerelease=False)
        self.content = b"new"
        self.updater = u.Updater(self.target, self.marker)
        for p in (patch.object(u, "PUBLIC_KEY", self.key.public_key().public_bytes_raw()),
                  patch.object(u, "request", self.request),
                  patch.object(u, "artifact", return_value=u.PORTABLE),
                  patch.object(u, "config_dir", return_value=self.root)):
            p.start()
            self.addCleanup(p.stop)

    def request(self, url):
        if url == u.LATEST:
            return io.BytesIO(json.dumps(self.release).encode())
        if url.endswith("/nxtgol-update.json"):
            return io.BytesIO(json.dumps(self.doc).encode())
        return io.BytesIO(self.content)

    def test_portable_preserves_data(self):
        db = sqlite3.connect(self.root / "history.db")
        self.addCleanup(db.close)
        db.execute("pragma journal_mode=wal")
        db.execute("create table history as select 37 as matches")
        db.commit()
        (self.root / "settings.json").write_bytes(b'{"theme":"dark"}')
        self.updater.run()
        self.assertEqual(self.target.read_bytes(), b"old")
        self.assertEqual(u.install(self.target, self.marker.read_text()), 0)
        self.assertEqual(self.target.read_bytes(), b"new")
        for parent in (self.root, next((self.folder / "backups").iterdir())):
            conn = sqlite3.connect(parent / "history.db")
            self.addCleanup(conn.close)
            self.assertEqual(conn.execute("select matches from history").fetchone(), (37,))
            self.assertEqual((parent / "settings.json").read_bytes(), b'{"theme":"dark"}')

    def test_installed(self):
        self.content = b"installer"
        u.artifact.return_value = self.setup.name
        self.updater.run()
        with patch.object(u.subprocess, "run", side_effect=lambda *a, **kw: self.target.write_bytes(b"new")) as run:
            self.assertEqual(u.install(self.target, self.marker.read_text()), 0)
            self.assertIn("/NORESTART", run.call_args.args[0])

    def test_legacy_manifest_preserves_2_1_asset_names(self):
        legacy_portable = self.setup.parent / "SofaScore.exe"
        legacy_setup = self.setup.parent / f"SofaScore-Setup-{self.version}.exe"
        legacy_portable.write_bytes(self.portable.read_bytes())
        legacy_setup.write_bytes(self.setup.read_bytes())
        legacy = sign(self.key, self.root, self.version, legacy=True)
        payload = legacy["payload"]
        self.key.public_key().verify(
            bytes.fromhex(legacy["signature"]),
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(),
        )
        self.assertEqual(payload["product"], "com.fraandm.sofascore")
        self.assertEqual(payload["files"], {
            legacy_portable.name: self.doc["payload"]["files"][self.portable.name],
            legacy_setup.name: self.doc["payload"]["files"][self.setup.name],
        })
        self.folder.mkdir(parents=True)
        cached = self.folder / "update.json"
        cached.write_text(json.dumps(legacy))
        self.updater.run()
        self.assertEqual(json.loads(cached.read_text()), legacy)
        self.assertEqual(u.install(self.target, self.marker.read_text()), 0)

    def test_changed_after_download(self):
        self.updater.run()
        (self.folder / u.PORTABLE).write_bytes(b"bad")
        self.assertEqual(u.install(self.target, self.marker.read_text()), 1)
        self.assertEqual(self.target.read_bytes(), b"old")

    def test_backup_required(self):
        self.updater.run()
        with patch.object(u, "backup", side_effect=OSError):
            self.assertEqual(u.install(self.target, self.marker.read_text()), 1)
        self.assertEqual(self.target.read_bytes(), b"old")

    def test_bad_manifest(self):
        self.doc["payload"]["files"][u.PORTABLE] = "0" * 64
        self.updater.run()
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.updater.status["state"], "error")

    def test_corrupt_download(self):
        self.content = b"damaged"
        self.updater.run()
        self.assertFalse(self.marker.exists())
        self.assertFalse((self.folder / u.PORTABLE).exists())

    def test_skip_unstable_old_or_mismatched(self):
        self.assertGreater(u.number("2.10.0"), u.number("2.9.0"))
        for changes in [dict(draft=True), dict(prerelease=True), dict(tag_name="v2.0.0"),
                        dict(tag_name="v" + u.__version__), dict(tag_name="v9.11.0"),
                        dict(tag_name="v../test")]:
            with patch.dict(self.release, changes):
                self.updater.run()
                self.assertFalse(self.marker.exists())
