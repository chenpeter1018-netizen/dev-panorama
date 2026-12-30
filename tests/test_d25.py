"""First-run and portability checks in an isolated extracted app directory."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from panorama.launch import REQUIRED
from panorama.server import Server
from panorama.store import Store

ROOT = Path(__file__).resolve().parents[1]


class StartPreview(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.outer = Path(folder.name)
        self.app = self.outer / "双语 preview"
        for path in (*REQUIRED, "panorama/launch.py", "start-D28.cmd", "start-D28.sh"):
            dest = self.app / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, dest)
        for path in (ROOT / "panorama").glob("*.py"):
            shutil.copyfile(path, self.app / "panorama" / path.name)

    def run_app(self, *args, cmd=None):
        entry = cmd or [
            sys.executable,
            "-I",
            "-B",
            str(self.app / "panorama/launch.py"),
        ]
        return subprocess.run(
            [*entry, *args],
            cwd=self.outer,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf8",
            errors="replace",
            check=False,
            timeout=20,
            env=dict(os.environ, PANORAMA_HOME=str(self.outer / "different")),
        )

    def test_check_does_not_initialize_or_touch_user_home(self):
        result = self.run_app("--check")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("SQLite", result.stdout)
        for path in (
            self.outer / ".panorama",
            self.app / ".panorama",
            self.outer / "different",
        ):
            self.assertFalse(path.exists())

    def test_launcher_from_another_directory(self):
        entry = (
            [str(self.app / "start-D28.cmd")]
            if os.name == "nt"
            else ["sh", str(self.app / "start-D28.sh")]
        )
        result = self.run_app("--check", cmd=entry)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Runtime and files OK", result.stdout)
        self.assertFalse((self.app / ".panorama").exists())

    def test_incomplete_extract(self):
        (self.app / "panorama/web/tour.css").unlink()
        result = self.run_app("--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Incomplete download", result.stdout)
        self.assertFalse((self.app / ".panorama").exists())

    def test_invalid_home_and_port(self):
        result = self.run_app("--port", "99999")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.app / ".panorama").exists())
        (self.app / ".panorama").write_text("keep", encoding="utf8")
        result = self.run_app()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Cannot open", result.stdout)
        self.assertEqual((self.app / ".panorama").read_text(), "keep")

    def test_other_workspace_port_never_reused(self):
        import threading

        other = Store(self.outer / "other")
        with Server(other) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                result = self.run_app("--port", str(server.server_port))
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn("--port 0", result.stdout)
                self.assertEqual(other.projects(), [])
                self.assertFalse((self.outer / "different").exists())
            finally:
                server.shutdown()
                thread.join()

    def test_clean_install_starts_empty(self):
        result = self.run_app("--check")
        self.assertEqual(result.returncode, 0)
        data = subprocess.check_output(
            [
                sys.executable,
                "-I",
                "-B",
                str(self.app / "panorama/bridge.py"),
                "--home",
                str(self.app / ".panorama/local"),
                "projects",
            ],
            cwd=self.outer,
        )
        self.assertEqual(json.loads(data), [])


class Distribution(unittest.TestCase):
    def test_preview_manifest_and_linked_assets(self):
        from tools.pack_preview import DOCS, manifest

        names = manifest(ROOT)
        self.assertIn("START-HERE.html", names)
        self.assertIn("panorama/launch.py", names)
        self.assertTrue(all((ROOT / p).is_file() for p in DOCS))
        self.assertFalse(any(".panorama" in name for name in names))

    def test_private_and_traversal_paths_are_blocked(self):
        from tools.pack_preview import manifest

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "tools").mkdir()
            (root / ".panorama").mkdir()
            for name in (
                ".panorama/nonpublic.md",
                ".env",
                "catalog.sqlite3",
                "secret.key",
            ):
                (root / name).write_text("private", encoding="utf8")
            for name in (
                ".panorama/nonpublic.md",
                ".env",
                "catalog.sqlite3",
                "secret.key",
                "../outside",
                "/absolute",
                "a\\\\b",
                "missing.md",
            ):
                (root / "tools/preview-files.txt").write_text(name, encoding="utf8")
                with self.assertRaises(ValueError, msg=name):
                    manifest(root)

    def test_broken_links_are_detected(self):
        from panorama.server import ASSETS
        from tools.pack_preview import check_links

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            names = [p.relative_to(ROOT).as_posix() for p, _ in ASSETS.values()]
            for name in names:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, root / name)
            names.append("D25.md")
            (root / "D25.md").write_text("[Guide](absent.md)", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "absent.md"):
                check_links(root, names)
