"""D21 readiness is a read-only preflight, never a grant or a claim."""

import json
import subprocess
import sys
from unittest.mock import patch

from test_core import A, B, Base, make_git
from test_d20 import OWNER, STAGE

from panorama.enable import enable
from panorama.readiness import readiness
from panorama.store import Store


class Readiness(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / "repo"
        self.git = make_git(self.root)
        enable(self.store, self.root, "test", desktop=False, launch=False)
        self.a = self.register(A, "Codex CLI")
        self.b = self.register(B, "claude")
        self.task = self.queue()

    def info(self, task=True, client="Codex", **kwargs):
        return readiness(
            self.store, "test", self.task if task else None, client, **kwargs
        )

    def grant(self):
        return self.apply("task.grant", task=self.task, session=self.a, scope="src")

    def start(self):
        self.grant()
        return self.apply("run.claim", A, task=self.task)["run"]

    def test_unverified_target_and_readonly_web(self):
        self.grant()
        before = self.state()
        by_tool = self.info(web=True)
        self.assertEqual(by_tool["outcome"], "review")
        self.assertEqual(by_tool["checks"]["access"]["code"], "check_grantee")
        self.assertEqual(by_tool["checks"]["checkpoint"]["status"], "na")
        self.assertNotIn(self.a, str(by_tool))
        by_ui = self.info(web=True, session=self.a)
        self.assertEqual(by_ui["checks"]["identity"]["code"], "selected")
        self.assertEqual(by_ui["outcome"], "ready")
        verified = self.info(token=A)
        self.assertEqual(verified["checks"]["identity"]["code"], "authenticated")
        self.assertEqual(verified["outcome"], "ready")
        self.assertFalse(self.info(False, token=A)["outcome"] == "ready")
        self.assertEqual(self.state(), before)
        self.assertTrue(self.store.preflight("test", self.task, A)["can_claim"])

    def test_bad_requests_and_isolation(self):
        self.denied("BAD_COMMAND", self.info, session=self.a)
        self.denied("BAD_COMMAND", self.info, web=True, token=A)
        self.denied("BAD_COMMAND", self.info, web=True, session=[])
        self.denied("BAD_COMMAND", self.info, client="unknown")
        self.denied("NOT_FOUND", self.info, web=True, session="S-000000000000")
        self.denied("SESSION_REQUIRED", self.info, token="unregistered")
        self.denied("BAD_COMMAND", readiness, self.store, "test", "", "Codex")
        self.denied("NOT_FOUND", readiness, self.store, "test", "T-999", "Codex")
        self.store.create({"id": "other", "name": "Other"})
        self.denied(
            "NOT_FOUND",
            readiness,
            self.store,
            "other",
            None,
            "Codex",
            web=True,
            session=self.a,
        )
        other = readiness(self.store, "other", None, "dsh")
        self.assertEqual(other["client"], "DeepSeek Harness")
        self.assertEqual(other["next"], "unbound")

    def test_same_platform_wrong_session_and_wrong_host(self):
        other = self.register("q" * 40, "Codex")
        self.grant()
        self.assertEqual(self.info(web=True, session=other)["next"], "other_session")
        self.assertEqual(
            self.info(token=A, client="Claude Code")["next"], "wrong_client"
        )
        self.assertEqual(
            self.info(token=B, client="Claude Code")["next"], "other_session"
        )
        self.assertEqual(self.info(token=A, client="codex cli")["outcome"], "ready")
        self.apply("task.revoke", task=self.task)
        self.assertEqual(self.info(token=A)["next"], "grant_required")

    def test_cli_privacy_and_no_mutation(self):
        profiles = self.home / "profiles/test"
        profiles.mkdir(parents=True)
        (profiles / "session-reader.key").write_text(A)
        self.apply("task.queue", title="other private task")
        self.grant()
        before = self.state()
        cli = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-B",
                    ".panorama/project.py",
                    "-s",
                    "reader",
                    "readiness",
                    self.task,
                    "--client",
                    "Codex",
                ],
                cwd=self.root,
            )
        )
        self.assertEqual(cli, self.info(token=A))
        self.assertEqual(
            cli,
            readiness(
                Store(self.home, readonly=True), "test", self.task, "Codex", token=A
            ),
        )
        for hidden in (
            str(self.home),
            str(self.root),
            A,
            B,
            self.b,
            "other private task",
            "a.txt",
            "reader.key",
            "claim_data",
        ):
            self.assertNotIn(hidden, str(cli))
        self.assertEqual(before, self.state())

    def test_rule_checks_and_stale_entry(self):
        self.grant()
        before = self.info(token=A)
        path = self.root / "AGENTS.md"
        path.write_text("private change\n" + path.read_text("utf8"), "utf8")
        after = self.info(token=A)
        self.assertEqual(before["rev"], after["rev"])
        self.assertNotEqual(before["stamp"], after["stamp"])
        self.assertNotIn("private change", str(after))
        (self.root / "CLAUDE.md").write_text("custom instructions")
        self.assertEqual(self.info(token=A)["outcome"], "ready")
        self.assertEqual(
            self.info(client="Claude Code")["checks"]["rules"]["code"], "check_files"
        )
        (self.root / "AGENTS.override.md").write_text("override")
        self.assertEqual(self.info(token=A)["outcome"], "review")
        entry = self.root / ".panorama/project.py"
        entry.write_text(
            entry.read_text("utf8") + "\nraise Exception('do not execute')", "utf8"
        )
        self.assertEqual(self.info(token=A)["next"], "entry_mismatch")

    def test_active_owner_missing_point_and_review(self):
        run = self.start()
        self.assertEqual(self.info(token=B, client="claude")["next"], "active")
        (self.root / "src/a.txt").write_text("edits")
        self.assertEqual(self.info(token=A)["checks"]["workspace"]["code"], "editing")
        self.apply("task.hold", task=self.task, note="stop confirmed")
        info = self.info(token=B, client="claude")
        self.assertEqual(info["checks"]["checkpoint"]["code"], "missing_checkpoint")
        self.assertEqual(info["outcome"], "blocked")
        reviewed = self.store.inspect("test", self.task)["reviewed"]
        point = self.apply(
            "task.recheck",
            task=self.task,
            note="reviewed",
            checks="ok",
            next="test",
            reviewed=reviewed,
        )["checkpoint"]
        transfer = {"task": self.task, "checkpoint": point, "previous": run}
        self.apply("task.grant", session=self.b, scope="src", **transfer)
        self.assertEqual(
            self.info(client="claude", token=B)["checks"]["checkpoint"]["id"], point
        )
        new = self.apply("run.claim", B, **transfer)["run"]
        self.assertEqual(self.info()["checks"]["checkpoint"]["code"], "wait_checkpoint")
        sub = self.apply(
            "run.submit", B, task=self.task, run=new, note="ready", checks="verified"
        )
        self.assertEqual(self.info()["next"], "review")
        self.apply("task.accept", task=self.task, checkpoint=sub["checkpoint"])
        self.assertEqual(self.info()["next"], "closed")

    def test_interruption_and_drift_without_revision_change(self):
        run = self.start()
        point = self.apply(
            "run.interrupt",
            A,
            task=self.task,
            run=run,
            note="private worker summary",
            checks="ok",
            next="test",
        )["checkpoint"]
        self.apply(
            "task.grant",
            task=self.task,
            session=self.b,
            scope="src",
            previous=run,
            checkpoint=point,
        )
        before = self.info(token=B, client="Claude Code")
        self.assertEqual(before["outcome"], "ready")
        self.assertNotIn("private worker summary", str(before))
        (self.root / "src/new.txt").write_text("changed")
        after = self.info(token=B, client="Claude Code")
        self.assertEqual(after["next"], "drift")
        self.assertEqual(after["rev"], before["rev"])
        self.assertNotEqual(after["stamp"], before["stamp"])
        self.assertEqual(after["outcome"], "blocked")
        self.assertNotIn("new.txt", str(after))
        self.assertFalse(self.store.preflight("test", self.task, B)["can_claim"])

    def test_overlap_and_workflow_guards(self):
        self.grant()
        other = self.queue()
        self.apply("task.grant", task=other, session=self.b, scope="src/a.txt")
        self.apply("run.claim", B, task=other)
        view = self.info(token=A)
        self.assertEqual(view["next"], "occupied")
        self.assertNotIn(other, str(view))
        self.apply("task.revoke", task=self.task)
        fid = self.apply(
            "flow.save", name="Review", steps=[OWNER, STAGE], source=None, flow=None
        )["definition"]["id"]
        self.apply("flow.bind", flow=fid, index=0, existing=self.task)
        self.assertEqual(self.info()["next"], "owner_only")
        self.apply("flow.pause", flow=fid, note="hold private reason")
        self.assertEqual(self.info()["next"], "paused")
        self.assertNotIn("private reason", str(self.info()))

    def test_project_receipts_are_not_task_receipts(self):
        self.apply("work.begin", A, note="turn")
        self.assertEqual(self.info(False)["checks"]["receipts"]["code"], "pending")
        self.apply("work.begin", A, note="next")
        self.assertEqual(self.info(False)["checks"]["receipts"]["code"], "gaps")
        self.assertEqual(self.info()["checks"]["receipts"]["code"], "no_history")

    def test_no_torn_reads(self):
        with patch("panorama.readiness.revision", side_effect=[90, 91]):
            self.denied("HANDOFF_STALE", self.info)
