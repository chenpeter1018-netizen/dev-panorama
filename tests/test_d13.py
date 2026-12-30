"""Receipt semantics, isolation, session attribution and explicit acknowledgements."""

import json
from io import BytesIO
from unittest.mock import patch

from test_core import A, B, Base, make_git

from panorama.guide import resume
from panorama.mcp import Tools
from panorama.observe import observe
from panorama.receipts import receipts
from panorama.rehearsal import rehearsal
from panorama.store import Store


class Receipts(Base):
    def setUp(self):
        super().setUp()
        self.a = self.register(A, "Codex")
        self.b = self.register(B, "DeepSeek Harness")

    def read(self, task=None):
        return receipts(Store(self.home, readonly=True), "test", task)

    def test_project_offer_is_scoped_once_and_read_only(self):
        start = self.apply("work.begin", A, note="turn")
        self.assertNotIn("ack_data", resume(self.store, "test"))
        data = resume(self.store, "test", token=A)
        self.assertEqual(self.state()["rev"], start["rev"])
        self.assertEqual(self.read()["issues"][0]["anchor"], start["rev"])
        self.denied("NOT_CURRENT", self.apply, "context.ack", B, **data["ack_data"])
        self.denied(
            "INVALID_RULES",
            self.apply,
            "context.ack",
            A,
            **data["ack_data"],
            rules="anything",
        )
        self.apply("work.begin", B, note="turn")
        for token in (A, B):
            self.denied(
                "STALE_CONTEXT", self.apply, "context.ack", token, **data["ack_data"]
            )
        fresh = resume(self.store, "test", token=A)
        cmd = self.cmd("context.ack", **fresh["ack_data"], rules="AGENTS.md")
        ack = self.store.apply("test", cmd, token=A)
        self.assertTrue(self.store.apply("test", cmd, token=A)["replayed"])
        self.assertEqual(resume(self.store, "test", token=A)["ack_rev"], ack["rev"])
        self.denied(
            "ALREADY_ACKNOWLEDGED", self.apply, "context.ack", A, **fresh["ack_data"]
        )
        self.apply(
            "turn.record", A, note="summary", checks="verified", blockers="pending"
        )
        self.assertNotIn("ack_data", resume(self.store, "test", token=A))
        data = self.read()
        self.assertEqual(len(data["issues"]), 1)
        self.assertEqual(data["turns"][0]["worker"]["id"], self.b)
        self.assertIsNone(data["turns"][0]["ack"])
        w = data["turns"][1]
        self.assertEqual(w["ack"]["note"], "AGENTS.md")
        self.assertEqual(w["summary"]["checks"], "verified")
        self.assertNotIn(fresh["ack_data"]["proof"], json.dumps(data))
        self.assertNotIn("credential", json.dumps(data))

    def test_owner_followup_never_implies_agent_summary(self):
        start = self.apply("work.begin", A, note="turn")
        self.apply("work.exit", A, note="exit 1")
        self.assertNotIn("ack_data", resume(self.store, "test", token=A))
        self.assertEqual(self.read()["issues"][0]["reason"], "no_summary")
        self.apply("turn.resolve", anchor=start["rev"], note="owner review")
        result = self.read()
        self.assertFalse(result["issues"])
        w = result["turns"][0]
        self.assertIsNone(w["summary"])
        self.assertEqual(w["resolved"]["note"], "owner review")
        self.assertEqual(w["stop"]["note"], "exit 1")
        self.apply("turn.record", A, note="late report")
        w = self.read()["turns"][0]
        self.assertEqual(w["summary"]["note"], "late report")
        self.assertEqual(w["resolved"]["note"], "owner review")

    def test_delayed_report_after_hook_stop(self):
        self.apply("work.begin", A, note="UserPromptSubmit")
        self.apply("work.stop", A, note="Stop")
        self.assertEqual(self.read()["issues"][0]["reason"], "no_summary")
        self.apply("turn.record", A, note="late report")
        data = self.read()
        self.assertFalse(data["issues"])
        self.assertEqual(len(data["turns"]), 1)
        self.assertEqual(data["turns"][0]["summary"]["note"], "late report")
        self.assertEqual(data["turns"][0]["stop"]["note"], "Stop")

    def test_manual_close_and_invalid_filters(self):
        task = self.queue()
        self.apply("task.finish", task=task, note="no development")
        data = self.read(task)
        self.assertEqual(data["counts"]["accepted"], 0)
        self.assertEqual(data["counts"]["manual"], 1)
        self.assertEqual(data["tasks"][0]["verdict"], "manual")
        self.denied("NOT_FOUND", self.read, "T-999")
        self.denied("BAD_COMMAND", self.read, [])

    def claim(self):
        root = self.home.parent / "git"
        make_git(root)
        self.store.bind("test", root)
        self.task = self.queue()
        self.apply("task.grant", session=self.a, task=self.task, scope="src")
        self.run = self.apply("run.claim", A, task=self.task)["run"]

    def next_run(self, session, token):
        cp = self.apply(
            "run.interrupt",
            A,
            task=self.task,
            run=self.run,
            note="done",
            checks="one test",
            next="continue",
        )
        link = {"previous": self.run, "task": self.task, "checkpoint": cp["checkpoint"]}
        grant = self.apply("task.grant", session=session, scope="src", **link)
        data = self.read(self.task)
        self.assertEqual(data["counts"]["transfers"], 0)
        self.assertEqual(data["tasks"][0]["history"][0]["target"]["id"], session)
        new = self.apply("run.claim", token, **link)
        return grant["rev"], new["run"]

    def test_transfer_requires_successor_and_acceptance_requires_owner(self):
        self.claim()
        self.apply("turn.record", B, task=self.task, note="task only")
        self.assertIsNone(self.read(self.task)["tasks"][0]["runs"][0]["summary"])
        proof = self.store.preflight("test", self.task, A, brief=True)["ack_data"]
        self.denied("NOT_CURRENT", self.apply, "context.ack", B, **proof)
        self.apply("context.ack", A, **proof)
        grant, new = self.next_run(self.b, B)
        self.denied("NOT_CURRENT", self.apply, "context.ack", A, **proof)
        self.apply("turn.record", B, task=self.task, run=new, note="second")
        submit = self.apply(
            "run.submit", B, task=self.task, run=new, note="candidate", checks="test"
        )
        data = self.read(self.task)
        self.assertEqual(data["counts"]["transfers"], 1)
        self.assertEqual(data["counts"]["accepted"], 0)
        self.assertEqual(data["counts"]["auto"], 1)
        first, second = data["tasks"][0]["runs"]
        self.assertEqual(first["ack"]["note"], "—")
        self.assertIsNone(second["ack"])
        self.assertEqual(second["from"]["platform"], "Codex")
        self.assertEqual(second["grant_rev"], grant)
        self.assertNotIn(grant, first["events"])
        self.assertEqual(second["summary"]["note"], "second")
        self.apply("task.accept", task=self.task, checkpoint=submit["checkpoint"])
        self.assertEqual(self.read()["counts"]["accepted"], 1)

    def test_platform_alias_and_resumption(self):
        self.claim()
        c = self.register("c" * 64, "Codex CLI")
        self.next_run(c, "c" * 64)
        data = self.read()
        self.assertEqual(data["counts"]["transfers"], 0)
        self.assertEqual(data["tasks"][0]["runs"][-1]["transfer"], "session")

    def test_same_session_is_not_platform_switch(self):
        self.claim()
        self.next_run(self.a, A)
        self.assertEqual(self.read()["tasks"][0]["runs"][-1]["transfer"], "resume")

    def test_failed_boundary_is_not_overwritten(self):
        self.claim()
        observe(
            self.store,
            "test",
            A,
            self.task,
            self.run,
            "codex",
            "one",
            BytesIO(b'{"type":"turn.started"}\n{"type":"turn.failed"}\n'),
        )
        self.apply("turn.record", A, task=self.task, run=self.run, note="failure")
        self.apply("task.hold", task=self.task, note="pause")
        other = self.apply("task.queue", title="unrelated")["task"]
        self.apply("turn.record", B, task=other, note="unrelated")
        data = self.read(self.task)
        self.assertEqual(data["issues"][0]["reason"], "incomplete")
        self.assertNotIn("unrelated", json.dumps(data))
        self.assertEqual(data["counts"]["transfers"], 0)
        self.assertIsNone(data["tasks"][0]["checkpoint"])

    def test_mcp_ack_only_on_scoped_write_binding(self):
        self.claim()
        profiles = self.home / "profiles" / "test"
        profiles.mkdir(parents=True)
        (profiles / "session-author.key").write_text(A)
        read = Tools(self.home, "test", self.task, "author")
        self.assertNotIn("ack_data", read.call("panorama_brief", {}))
        self.denied("TOOL_NOT_AVAILABLE", read.call, "panorama_ack", {})
        writer = Tools(self.home, "test", self.task, "author", True)
        data = writer.call("panorama_brief", {})["ack_data"]
        self.assertNotIn("task", data)
        args = dict(data, request="ack", rules="AGENTS.md")
        self.denied(
            "INVALID_ARGUMENTS", writer.call, "panorama_ack", dict(args, task="T-002")
        )
        ack = writer.call("panorama_ack", args)
        self.assertEqual(ack["run"], self.run)
        self.assertTrue(writer.call("panorama_ack", args)["replayed"])
        self.assertEqual(self.read()["counts"]["summaries"], 0)

    def test_rehearsal_never_touches_current_store(self):
        before = self.state()
        result = rehearsal()
        self.assertEqual(before, self.state())
        self.assertEqual(result["status"], "review")
        self.assertTrue(result["matched"])
        self.assertFalse(result["models"])
        self.assertEqual(len(result["stages"]), 2)
        with patch("panorama.rehearsal.exercise", side_effect=ValueError()):
            self.denied("CHECK_FAILED", rehearsal)
