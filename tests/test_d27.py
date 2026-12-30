"""Desktop runtime boundaries. Windows binary tests live in tools/check_windows.py."""
import json
from pathlib import Path
from hashlib import sha256
import tempfile
import unittest
from unittest.mock import patch

from panorama import edition
from panorama.desktop import inspect_data, verify_files
from panorama.store import Store, Problem


class Desktop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.home = self.folder / "Dev Panorama" / "local"

    def test_independent_home_without_writes(self):
        with patch.object(edition, "DESKTOP", True), patch.dict(
            "os.environ", LOCALAPPDATA=str(self.folder), PANORAMA_HOME="ignored"
        ):
            self.assertEqual(Path(edition.default_home()), self.home)
            self.assertEqual(inspect_data(self.home), "new")
            self.assertFalse(self.home.exists())

    def test_missing_environment_never_falls_back(self):
        with patch.object(edition, "DESKTOP", True), patch.dict("os.environ", LOCALAPPDATA=""):
            with self.assertRaisesRegex(Problem, "DATA_PATH"):
                edition.default_home()

    def test_orphaned_records_do_not_create_empty_catalog(self):
        self.home.mkdir(parents=True)
        path = self.home / "project-luma.sqlite3"
        path.write_bytes(b"keep")
        with self.assertRaisesRegex(Problem, "CATALOG_MISSING"):
            inspect_data(self.home)
        self.assertEqual(list(self.home.iterdir()), [path])
        self.assertEqual(path.read_bytes(), b"keep")

    def test_catalog_is_checked_read_only(self):
        self.home.mkdir(parents=True)
        path = self.home / "catalog.sqlite3"
        for data in (b"", b"invalid file" * 200):
            path.write_bytes(data)
            with self.assertRaisesRegex(Problem, "CATALOG_INVALID"):
                inspect_data(self.home)
            self.assertEqual(path.read_bytes(), data)

    def test_missing_project_is_detected(self):
        store = Store(self.home)
        store.create({"id":"studio","name":"Luma"})
        self.assertEqual(inspect_data(self.home), "ready")
        store.path("studio").rename(self.home / "moved")
        with self.assertRaisesRegex(Problem, "PROJECT_MISSING"):
            inspect_data(self.home)
        self.assertFalse(store.path("studio").exists())

    def test_incomplete_or_mixed_package(self):
        paths = ["runtime/python.exe", "panorama/server.py", "panorama/web/app.js"]
        for name in paths:
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
        manifest = self.folder / "distribution.json"
        manifest.write_text(json.dumps(dict.fromkeys(paths,sha256(b"fixture").hexdigest())))
        verify_files(self.folder)
        path.write_bytes(b"different")
        with self.assertRaisesRegex(Problem,"PACKAGE"):
            verify_files(self.folder)
        path.unlink()
        with self.assertRaisesRegex(Problem,"PACKAGE"):
            verify_files(self.folder)

