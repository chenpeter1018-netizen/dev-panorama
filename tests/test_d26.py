"""Portable records, detached ownership, old directories and the browser boundary."""
import base64
import json
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from test_core import A, Base, make_git
from test_d17 import query, snapshot
from test_d24 import seed_report
from panorama import backup, storage
from panorama.drafts import drafts
from panorama.knowledge import library
from panorama.store import Store, digest
from panorama.task_report import generate
from panorama.versions import versions


class Migration(Base):
    def setUp(self):
        super().setUp()
        self.tmp = self.home.parent
        self.file = self.tmp / "项目.dpbackup"
        self.center = storage.DataCenter(self.store, 0)

    def attach(self):
        library(self.store, dict(action="import", project="test", path="data.md",
                                 content=base64.b64encode("你好".encode()).decode()))

    def copy(self):
        info = backup.export(self.store, "test", self.file)
        self.assertEqual(backup.scan(backup.file_records(self.file))["fingerprint"], info["fingerprint"])
        result = backup.restore(self.store, backup.file_records(self.file), "copy", info["fingerprint"])
        self.assertEqual(result["rev"], self.store.state("copy")["rev"])
        return info["counts"]

    def test_history_and_knowledge(self):
        root = self.tmp / "src"
        make_git(root)
        self.store.bind("test", root)
        seed_report(self.store, "test")
        self.attach()
        drafts(self.store, snapshot())
        versions(self.store, dict(project="test", action="save", name="D25", title="Example"))
        before = self.state()
        counts = self.copy()
        self.assertEqual(before, self.state())
        self.assertEqual(counts["planner_drafts"], 1)
        self.assertEqual(counts["checkpoints"], 3)
        new = self.store.state("copy")
        self.assertIsNone(new["project"]["root"])
        self.assertEqual(new["events"][0]["op"], "project.restore")
        for key in ("runs", "checkpoints", "tasks"):
            self.assertEqual(before[key], new[key])
        with closing(self.store.open("copy")) as db:
            self.assertEqual(db.execute("SELECT body FROM knowledge").fetchone()[0], "你好".encode())
        new_root = self.tmp / "new"
        make_git(new_root)
        self.store.bind("copy", new_root)
        versions_list = versions(self.store, dict(project="copy"))
        self.assertEqual(versions_list["history"][0]["name"], "D25")
        self.assertTrue(versions_list["diff"]["baseline"])

    def test_detaches_authority_and_reports_pause(self):
        root = self.tmp / "git"
        make_git(root)
        self.store.bind("test", root)
        sid = self.register(A, "Codex")
        task = self.queue()
        self.apply("task.grant", session=sid, task=task, scope="src")
        self.apply("run.claim", A, task=task)
        other = self.queue()
        self.apply("task.grant", session=sid, task=other, scope=".gitignore")
        counts = self.copy()
        self.assertEqual((counts["running"], counts["grants"]), (1, 1))
        self.assertNotIn(digest(A), self.file.read_text("utf8"))
        new = self.store.state("copy")
        self.assertTrue(all(s["archived"] for s in new["sessions"]))
        self.assertFalse(any(t["grant_to"] for t in new["tasks"]))
        self.assertEqual({t["status"] for t in new["tasks"]}, {"interrupted", "queued"})
        self.assertTrue(new["runs"][0]["ended"])
        self.assertEqual(generate(self.store, "copy", task, "en")["phase"], "recovered")
        self.denied("SESSION_REQUIRED", self.store.preflight, "copy", task, A)
        cmd = self.cmd("task.grant", task=other, session=sid, scope=".gitignore")
        cmd["expected_rev"] = new["rev"]
        self.denied("NOT_FOUND", self.store.apply, "copy", cmd, web=True)

    def test_collision_integrity_and_no_partial_import(self):
        self.queue()
        info = backup.export(self.store, "test", self.file)
        self.denied("BACKUP_DESTINATION", backup.export, self.store, "test", self.file)
        self.denied("ID_TAKEN", backup.restore, self.store, backup.file_records(self.file),
                    "test", info["fingerprint"])
        self.file.write_bytes(self.file.read_bytes().replace(b"Test task", b"tamper"))
        self.denied("BACKUP_INVALID", backup.restore, self.store, backup.file_records(self.file),
                    "copy", info["fingerprint"])
        self.assertFalse(self.store.path("copy").exists())
        self.assertEqual(len(self.store.projects()), 1)
        with patch.object(backup, "MAX_TOTAL", 8):
            self.denied("BACKUP_LIMIT", backup.scan, backup.file_records(self.file))

    def test_old_catalog_read_only_and_stale_without_revision(self):
        app = self.tmp / "old app"
        old = Store(app / ".panorama" / "local")
        (app / "panorama").mkdir()
        (app / "panorama" / "__init__.py").write_text('"""Dev Panorama D25."""\nraise RuntimeError()')
        old.create(dict(id="old", name="Older"))
        for folder in [app, app / ".panorama", old.home]:
            legacy = storage.previous(folder, self.home)
            self.assertTrue(legacy.readonly)
            self.assertEqual(storage.inventory(legacy)["version"], "D25")
        self.denied("SAME_HOME", storage.previous, self.home, self.home)
        self.denied("OLD_HOME_MISSING", storage.previous, app / "panorama", self.home)
        center = storage.DataCenter(old, 0)
        with patch("panorama.storage.choose_directory", return_value=self.home):
            pick = center.handle(dict(action="older"))
        args = dict(action="select", ticket=pick["ticket"], project="test")
        info = center.handle(args)
        self.attach()
        self.assertEqual(info["rev"], self.state()["rev"])
        attempt = dict(action="restore", ticket=info["ticket"], target="copy")
        self.denied("BACKUP_CHANGED", center.handle, attempt)
        self.denied("SELECTION_EXPIRED", center.handle, attempt)
        attempt["ticket"] = center.handle(args)["ticket"]
        before = self.store.path("test").read_bytes()
        self.assertEqual(center.handle(attempt)["project"], "copy")
        self.assertEqual(self.store.path("test").read_bytes(), before)
        self.assertEqual(old.state("copy")["rev"], info["rev"] + 1)

    def test_unassigned_drafts_are_separate(self):
        self.denied("BACKUP_EMPTY", backup.export, self.store, None, self.file)
        saved = drafts(self.store, snapshot(host=None))
        drafts(self.store, snapshot())
        self.assertEqual(backup.scan(backup.project_records(self.store, "test"))["counts"]["planner_drafts"], 1)
        info = backup.export(self.store, None, self.file)
        self.assertEqual(info["counts"]["planner_drafts"], 1)
        restored = backup.restore(self.store, backup.file_records(self.file), None, info["fingerprint"])
        self.assertEqual(restored["drafts"], 1)
        ids = {x["id"] for x in drafts(self.store, query(host=None))["items"]}
        self.assertIn(saved["id"], ids)
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(self.store.projects()), 1)

    def test_no_browser_paths_and_expiring_selection(self):
        self.denied("BAD_COMMAND", self.center.handle, dict(action="open", path=str(self.file)))
        self.denied("BAD_COMMAND", self.center.handle, dict(action="backup", project=None, path="."))
        with patch("panorama.storage.choose_directory", return_value=self.tmp):
            saved = self.center.handle(dict(action="backup", project="test"))
        with patch("panorama.storage.choose_backup", return_value=Path(saved["file"])):
            info = self.center.handle(dict(action="open"))
        with patch("panorama.storage.monotonic", return_value=1e20):
            self.denied("SELECTION_EXPIRED", self.center.handle,
                        dict(action="restore", ticket=info["ticket"], target="copy"))
        with patch("panorama.storage.desktop_shortcut", return_value="missing") as check:
            current = self.center.handle(dict(action="status", project="test"))["current"]
            check.assert_called_once_with(self.store, "test", 0, inspect_only=True)
            self.assertEqual(current["entry"], "detached")

    def test_plan_and_active_draft_follow_the_new_project(self):
        from test_d14 import request
        from panorama.planning import confirm, read

        confirm(self.store, request(id="studio", name="Studio"))
        spec = read(self.store, "studio")["spec"]
        drafts(self.store, snapshot(host="studio", mode="active", spec=spec, base=1))
        info = backup.export(self.store, "studio", self.file)
        backup.restore(self.store, backup.file_records(self.file), "studio-two", info["fingerprint"])
        self.assertEqual(read(self.store, "studio-two")["spec"]["id"], "studio-two")
        self.assertEqual(read(self.store, "studio")["spec"]["id"], "studio")
        args = dict(mode="active", host="studio-two")
        row = drafts(self.store, query(**args))["items"][0]
        active = drafts(self.store, query("read", id=row["id"], **args))
        self.assertEqual(active["plan"]["spec"]["id"], "studio-two")
        self.assertFalse(active["stale"])
        self.assertEqual(len(self.store.state("studio-two")["tasks"]), 3)

    def test_command_line_roundtrip(self):
        cli = [sys.executable, "-B", "-m", "panorama", "--home", str(self.home)]
        def run(*args):
            return json.loads(subprocess.check_output([*cli, "storage", *args]))
        run("backup", "--id", "test", "--output", str(self.file))
        info = run("preview", "--file", str(self.file))
        self.assertEqual(run("restore", "--file", str(self.file), "--expected",
                             info["fingerprint"], "--as", "copy")["project"], "copy")
        self.assertNotEqual(subprocess.run([*cli, "-p", "test", "storage", "status"],
                                          capture_output=True).returncode, 0)

