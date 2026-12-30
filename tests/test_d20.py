"""D20. Workflows retain task-level grants, review gates and receipts."""

import json
import sqlite3
import subprocess
import sys
from contextlib import closing

from test_core import A, B, Base, make_git

from panorama.handoff import handoff
from panorama.mcp import Tools
from panorama.workflow import read

STAGE = {
    "role_id": "product",
    "client": "Codex",
    "title": "Scope",
    "inputs": "Idea",
    "deliverable": "Requirements",
    "checks": "Reproduce",
    "handoff": "Confirm scope",
}
OWNER = dict(
    STAGE,
    role_id="@owner",
    client="Owner",
    title="Only at review",
    checks="Private future step",
)


class Workflow(Base):
    def save(self, stages=None, flow=None, source=None):
        return self.apply(
            "flow.save",
            flow=flow,
            name="Demo",
            source=source,
            steps=[STAGE, OWNER] if stages is None else stages,
        )["definition"]["id"]

    def flow(self):
        return self.state()["workflow"]

    def link(self, flow, index=0, existing=None):
        return self.apply("flow.bind", flow=flow, index=index, existing=existing)[
            "task"
        ]

    def test_no_implicit_effect_and_validation(self):
        actor = self.register(A, "Codex")
        self.assertTrue(actor)
        self.assertIsNone(self.flow())
        self.denied("FORBIDDEN", self.apply, "flow.save", A)
        self.denied("FLOW_SIZE", self.save, [])
        self.denied("FLOW_SIZE", self.save, [STAGE] * 13)
        for kw in (
            {"client": "Ghost"},
            {"role_id": "@owner"},
            {"role_id": "unknown"},
            {"client": "Owner"},
        ):
            self.denied("FLOW_ROLE", self.save, [dict(STAGE, **kw)])
        self.denied(
            "PRIVATE_PLAN", self.save, [dict(STAGE, checks="https://example.org")]
        )
        self.denied("BAD_COMMAND", self.save, [dict(STAGE, hidden=True)])
        self.denied("NOT_FOUND", self.save, source="T-001")
        fid = self.save()
        self.assertEqual(self.flow()["status"], "pending")
        self.assertEqual(self.state()["tasks"], [])
        self.denied("FLOW_ACTIVE", self.save)
        self.denied("FLOW_UNCHANGED", self.save, flow=fid)
        self.denied("FLOW_LOCKED", self.link, fid, 1)
        self.denied("FLOW_LOCKED", self.link, True)
        self.denied("FLOW_LOCKED", self.link, fid, False)
        self.denied("FORBIDDEN", self.apply, "flow.pause", A, flow=fid, note="stop")
        cli = subprocess.check_output(
            [
                sys.executable,
                "-B",
                "-m",
                "panorama",
                "--home",
                str(self.home),
                "-p",
                "test",
                "workflow",
            ]
        )
        self.assertEqual(json.loads(cli), read(self.store, "test"))
        self.assertEqual(json.loads(cli)["workflow"], self.flow())

    def test_atomicity_idempotency_and_revision(self):
        fid = self.save()
        cmd = self.cmd("flow.bind", flow=fid, index=0, existing=None)
        with closing(self.store.open("test")) as db:
            db.execute("""CREATE TRIGGER reject_flow BEFORE INSERT ON events WHEN new.op='flow.bind'
                     BEGIN SELECT RAISE(ABORT,'simulated failure'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                self.store.apply("test", cmd, web=True)
            self.assertEqual(self.state()["tasks"], [])
            self.assertEqual(self.state()["rev"], cmd["expected_rev"])
            db.execute("DROP TRIGGER reject_flow")
        result = self.store.apply("test", cmd, web=True)
        self.assertEqual(result["rev"], cmd["expected_rev"] + 2)
        self.assertTrue(self.store.apply("test", cmd, web=True)["replayed"])
        self.denied(
            "STALE", self.store.apply, "test", dict(cmd, request="another"), web=True
        )
        self.denied("FLOW_LOCKED", self.link, fid)
        self.assertEqual(len(self.state()["tasks"]), 1)
        self.assertFalse(self.state()["tasks"][0]["grant_to"])
        self.assertFalse(self.state()["runs"])

    def test_pause_link_detach_and_freeze(self):
        tid = self.queue()
        fid = self.save(source=tid)
        self.apply("flow.pause", flow=fid, note="Wait for input")
        self.denied("FLOW_PAUSED", self.link, fid)
        self.apply("flow.resume", flow=fid)
        self.assertEqual(tid, self.link(fid, existing=tid))
        self.assertEqual(self.flow()["locked"], 1)
        self.assertEqual(self.state()["tasks"][0]["title"], "Test task")
        self.denied("FLOW_LOCKED", self.save, [OWNER, STAGE], fid, tid)
        self.denied("FLOW_LOCKED", self.save, flow=fid)
        self.save([STAGE, dict(OWNER, checks="Do checkout")], fid, tid)
        self.apply("flow.pause", flow=fid, note="Wait")
        self.assertEqual(
            handoff(self.store, "test", tid, with_map=False)["gate"], "paused"
        )
        self.denied("FLOW_PAUSED", self.save, [STAGE], fid, tid)
        self.assertTrue(self.state()["tasks"][0]["workflow_step"]["paused"])
        self.denied("FLOW_PAUSED", self.apply, "task.finish", task=tid, note="manual")
        self.denied(
            "FLOW_PAUSED",
            self.apply,
            "task.grant",
            task=tid,
            session="invalid",
            scope="src",
        )
        self.denied("FLOW_BUSY", self.apply, "flow.detach", flow=fid, task=tid)
        self.apply("flow.resume", flow=fid)
        self.apply("flow.detach", flow=fid, task=tid)
        self.assertEqual(self.flow()["locked"], 0)
        self.assertNotIn("workflow_step", self.state()["tasks"][0])
        self.assertEqual(self.state()["tasks"][0]["status"], "queued")
        other = self.link(fid)
        self.assertNotEqual(tid, other)
        self.apply("task.finish", task=other, note="manual")
        self.assertTrue(self.flow()["steps"][0]["manual"])
        self.assertEqual(self.flow()["index"], 1)
        self.denied("FLOW_BUSY", self.link, fid, 1, other)
        self.link(fid, 1, tid)
        worker = self.register(A, "Codex")
        self.assertEqual(
            handoff(self.store, "test", tid, with_map=False)["gate"], "owner_only"
        )
        self.denied(
            "FLOW_OWNER",
            self.apply,
            "task.grant",
            task=tid,
            session=worker,
            scope="src",
        )
        self.apply("task.finish", task=tid, note="approved")
        self.assertEqual(self.flow()["status"], "complete")
        another = self.save()
        self.assertGreater(another, fid)
        self.apply("flow.pause", flow=another, note="New plan")
        self.assertFalse(self.state()["tasks"][0]["workflow_step"]["paused"])
        self.assertEqual(self.flow()["index"], 0)
        self.assertEqual(self.flow()["locked"], 0)

    def test_review_handoff_and_pinned_brief(self):
        root = self.home.parent / "repo"
        make_git(root)
        self.store.bind("test", root)
        a = self.register(A, "Codex")
        b = self.register(B, "Claude Code")
        fid = self.save()
        tid = self.link(fid)
        self.denied("GRANT_REQUIRED", self.apply, "run.claim", A, task=tid)
        self.apply("task.grant", task=tid, session=a, scope="src")
        self.denied("FLOW_BUSY", self.apply, "flow.pause", flow=fid, note="stop")
        self.denied("FLOW_BUSY", self.apply, "flow.detach", flow=fid, task=tid)
        run = self.apply("run.claim", A, task=tid)["run"]
        self.denied("FLOW_BUSY", self.apply, "flow.pause", flow=fid, note="stop")
        profiles = self.home / "profiles/test"
        profiles.mkdir(parents=True)
        (profiles / "session-author.key").write_text(A)
        reader = Tools(self.home, "test", tid, "author")
        task = reader.call("panorama_task", {})
        brief = reader.call("panorama_brief", {})
        step = task["task"]["workflow_step"]
        self.assertEqual(brief["workflow_step"], step)
        self.assertEqual(step["checks"], STAGE["checks"])
        self.assertNotIn(OWNER["checks"], str([brief, task]))
        self.denied("TOOL_NOT_AVAILABLE", reader.call, "panorama_workflow", {})
        data = {"task": tid, "note": "draft", "checks": "ok", "next": "review"}
        sub = self.apply("run.submit", A, run=run, **data)
        self.assertEqual(self.flow()["status"], "review")
        self.denied("FLOW_LOCKED", self.link, fid, 1)
        self.apply("flow.pause", flow=fid, note="review in progress")
        self.denied(
            "FLOW_PAUSED",
            self.apply,
            "task.accept",
            task=tid,
            checkpoint=sub["checkpoint"],
        )
        self.apply("flow.resume", flow=fid)
        self.apply("task.return", task=tid, note="needs changes")
        self.assertEqual(self.flow()["status"], "interrupted")
        transfer = {
            "task": tid,
            "previous": run,
            "checkpoint": self.flow()["steps"][0]["checkpoint"],
        }
        self.apply("task.grant", session=b, scope="src", **transfer)
        new = self.apply("run.claim", B, **transfer)["run"]
        for item in (
            reader.call("panorama_task", {}),
            reader.call("panorama_brief", {}),
            handoff(self.store, "test", tid, with_map=False),
        ):
            self.assertEqual(item["requested_changes"]["note"], "needs changes")
            self.assertEqual(item["requested_changes"]["run"], run)
        self.assertEqual(self.flow()["steps"][0]["run"], new)
        sub = self.apply("run.submit", B, run=new, **data)
        self.apply("task.accept", task=tid, checkpoint=sub["checkpoint"])
        self.assertFalse(self.flow()["steps"][0]["manual"])
        self.assertEqual(self.flow()["index"], 1)
        self.assertEqual(len(self.state()["tasks"]), 1)
