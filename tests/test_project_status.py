import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools.install_context_hooks import install
from tools.project_status import context, validation
from tools.summarize_project import refresh


class ContextTests(unittest.TestCase):
    def setUp(self):
        # Isolate temporary repos from caller Git overrides and global hooks.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.enterContext(patch.dict(os.environ, env, clear=True))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.memory = self.root / "memory"
        self.memory.mkdir()
        (self.memory / "INDEX.md").write_text("privado")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, stdout=subprocess.PIPE)

    def test_summary(self):
        self.git("init")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-m", "privado")
        self.assertIsNone(context(self.root)[1])
        path = refresh(self.root)
        stamp = path.stat().st_mtime_ns
        self.assertNotIn(b"privado", path.read_bytes())
        self.assertEqual(refresh(self.root).stat().st_mtime_ns, stamp)
        for content in (path.read_bytes() + b"manual", b"manual"):
            path.write_bytes(content)
            with self.assertRaises(ValueError):
                refresh(self.root)
            self.assertEqual(path.read_bytes(), content)

    def test_existing_hook(self):
        self.git("init")
        hooks = self.root / ".git/hooks"
        hooks.mkdir(exist_ok=True)
        existing = hooks / "post-merge"
        existing.write_bytes(b"manual")
        with self.assertRaises(FileExistsError):
            install(self.root)
        self.assertEqual(existing.read_bytes(), b"manual")
        self.assertFalse((hooks / "post-commit").exists())

    def test_read_only(self):
        path = self.root / "test.db"
        self.assertIn("ausente", validation(path))
        self.assertFalse(path.exists())
        db = sqlite3.connect(path)
        db.executescript("""
            CREATE TABLE fixtures(id,registered,kickoff,league);
            CREATE TABLE predictions(id,created,base,candidate);
            CREATE TABLE results(id);
            CREATE TABLE voided(id);
            INSERT INTO fixtures VALUES (1,1,5,1),(2,1,5,2),(3,1,5,3);
            INSERT INTO predictions VALUES (1,2,1,1),(2,5,1,1),(3,2,1,1);
            INSERT INTO results VALUES (1),(2),(3);
            INSERT INTO voided VALUES (3);
        """)
        db.close()
        before = path.read_bytes()
        self.assertIn("1/500", validation(path))
        self.assertEqual(before, path.read_bytes())
