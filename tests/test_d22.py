"""The relay lab is independent of the owner's projects. No AI client required."""

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from unittest.mock import patch

from test_core import Base

from panorama.relay import handle, location, report
from panorama.store import Store


class RelayFixture(Base):
    def setUp(self):
        super().setUp()
        self.start = self.state()
        self.startPatch = patch(
            "panorama.relay.tempfile.gettempdir", return_value=str(self.home.parent)
        )
        self.startPatch.start()
        self.addCleanup(self.startPatch.stop)
        self.new = {
            "action": "create",
            "first": "Codex",
            "second": "DeepSeek Harness",
            "latest": None,
            "request": "first",
        }

    def tearDown(self):
        self.assertEqual(self.start, self.state())
        self.assertEqual([p["id"] for p in self.store.projects()], ["test"])

    def create(self, **edits):
        self.new.update(edits)
        c = handle(self.store, self.new)["case"]
        self.assertEqual(c["phase"], "join")
        self.key = c["id"]
        self.folder = Path(c["folder"])
        self.src = self.folder / "src"
        self.lab = Store(location(self.key) / "memory")
        return c

    def current(self):
        return report(self.store, self.key)["case"]

    def command(self, token, op, **data):
        rev = self.lab.state(self.key)["rev"]
        return self.lab.apply(
            self.key,
            {"op": op, "expected_rev": rev, "request": uuid.uuid4().hex, "data": data},
            token=token,
        )

    def register_host(self, token, name):
        return self.command(token, "session.register", platform=name, agent="fixture")[
            "session"
        ]

    def access(self, c, sid, op="grant"):
        return handle(
            self.store,
            {
                "action": op,
                "id": c["id"],
                "session": sid,
                "rev": c["rev"],
                "stamp": c["stamp"],
                "request": uuid.uuid4().hex,
            },
        )["case"]

    def run_step(self, i=0, change_zh=False, ack=True, marker=True, suffix=""):
        token = str(i) * 50
        sid = self.register_host(token, ["Codex", "dsh", "Codex"][i])
        granted = self.access(self.current(), sid)
        if not i:
            self.marker = granted["marker"]
        else:
            self.assertNotIn(self.marker, json.dumps(granted))

        def brief():
            return self.lab.preflight(self.key, "T-001", token, brief=True)

        data = brief()
        if i:
            self.assertIn(self.marker, data["checkpoint"]["note"])
        run = self.command(token, "run.claim", **data["claim_data"])["run"]
        if ack:
            self.command(token, "context.ack", rules="AGENTS.md", **brief()["ack_data"])
        if not i:
            (self.src / "zh.txt").write_bytes("立即预约\n".encode())
        if i == 1:
            (self.src / "en.txt").write_bytes(b"Book now\n")
        if change_zh:
            (self.src / "zh.txt").write_bytes("立即预约".encode())
        self.command(
            token,
            "run.submit" if i == 2 else "run.interrupt",
            task="T-001",
            run=run,
            note="done " + (self.marker if marker else "DP-missing") + suffix,
            checks="labels",
            next="review",
        )
        return self.current()


class RelayTests(RelayFixture):
    def test_independent_replay_and_readonly_catalog(self):
        self.assertIsNone(report(self.store)["case"])
        self.assertFalse((self.home / "relay.sqlite3").exists())
        self.denied(
            "RELAY_CLIENTS", handle, self.store, {**self.new, "second": "Codex"}
        )
        self.denied("BAD_COMMAND", handle, self.store, {**self.new, "path": "outside"})
        self.denied("READ_ONLY", handle, Store(self.home, readonly=True), self.new)
        c = self.create()
        self.assertEqual(handle(self.store, self.new)["case"], c)
        self.denied("ID_REUSED", handle, self.store, {**self.new, "second": "OpenCode"})
        self.denied("STALE", handle, self.store, {**self.new, "request": "second"})
        self.denied("NOT_FOUND", report, self.store, "../../bad")
        another = self.create(latest=c["id"], request="second", second="OpenClaw")
        self.assertNotEqual(another["folder"], c["folder"])
        self.assertEqual(report(self.store, c["id"])["case"], c)
        self.assertEqual(self.current(), another)
        self.folder.rename(self.folder.with_name("archived"))
        self.assertEqual(self.current()["phase"], "unavailable")
        self.assertFalse(self.folder.exists())

    def test_grant_validation_stale_rev_and_revocation(self):
        self.create()
        sid = self.register_host("a" * 50, "Codex CLI")
        c = self.current()
        wrong = self.register_host("b" * 50, "dsh")
        self.denied("STALE", self.access, c, sid)
        c = self.current()
        self.assertEqual(c["sessions"], [sid])
        self.denied("BAD_STATE", self.access, c, wrong)
        granted = self.access(c, sid)
        self.assertEqual(granted["status"], "queued")
        self.assertEqual(granted["grant"], sid)
        self.denied("BAD_STATE", self.access, granted, wrong, "revoke")
        revoked = self.access(granted, sid, "revoke")
        self.assertEqual(revoked["phase"], "authorize")
        self.assertNotIn("marker", revoked)
        self.assertNotIn("a" * 50, json.dumps(revoked))

    def test_rules_and_drift_block_grants_even_without_revision_change(self):
        self.create()
        sid = self.register_host("s" * 50, "Codex")
        c = self.current()
        for path in (
            "AGENTS.md",
            "CLAUDE.md",
            ".agents/skills/dev-panorama/SKILL.md",
            ".claude/skills/dev-panorama/SKILL.md",
            ".panorama/project.py",
            "src/draft.txt",
            "src/zh.txt",
        ):
            target = self.folder / path
            old = target.read_bytes()
            target.write_bytes(old + b"extra")
            self.assertEqual(self.current()["phase"], "blocked", path)
            self.denied("STALE", self.access, c, sid)
            target.write_bytes(old)
        (self.src / "draft.txt").unlink()
        os.link(self.src / "en.txt", self.src / "draft.txt")
        self.assertEqual(self.current()["phase"], "unavailable")

    def test_three_sessions_two_transfers_and_owner_review(self):
        self.create()
        self.register_host("x" * 50, "Codex")
        self.register_host("y" * 50, "DeepSeek Harness")
        for i in range(3):
            c = self.run_step(i)
            self.assertEqual(c["phase"], "review" if i == 2 else "join", c)
            self.assertEqual(c["sessions"], [])
            self.assertEqual(c["completed"], i + 1)
            self.assertEqual(c["transfers"], i)
            self.assertEqual(c["stages"][i]["summary"], "turn.auto")
        self.assertNotIn(self.marker, json.dumps(c))
        (self.src / "draft.txt").write_bytes(b"altered")
        self.assertEqual(self.current()["phase"], "blocked")

    def test_second_step_preserves_first_bytes(self):
        self.create()
        self.run_step()
        c = self.run_step(1, change_zh=True)
        self.assertEqual(c["phase"], "blocked")
        self.assertFalse(c["stages"][1]["checks"]["files"])

    def test_no_credit_without_marker_or_ack(self):
        self.create()
        c = self.run_step(ack=False, marker=False)
        self.assertEqual(c["phase"], "blocked")
        self.assertFalse(c["stages"][0]["checks"]["ack"])
        self.assertFalse(c["stages"][0]["checks"]["marker"])
        self.assertEqual(c["completed"], 0)

    def test_cli_walkthrough_uses_project_wrapper_and_manual_summaries(self):
        self.create(second="Claude Code")

        def cli(*args):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "-B", ".panorama/project.py", *args],
                    cwd=self.folder,
                )
            )

        self.assertEqual(cli("resume", "T-001")["project"], self.key)
        for i, name in enumerate(("Codex", "Claude Code", "Codex")):
            begin = cli("begin", "--platform", name, "--no-open")
            self.assertFalse(begin["opened"])

            def call(*args, profile=begin["profile"]):
                return cli("-s", profile, *args)

            def operation(op, b, **fields):
                flags = [v for k, value in fields.items() for v in ("--" + k, value)]
                return call(
                    "call",
                    op,
                    "--rev",
                    str(b["rev"]),
                    "--request",
                    uuid.uuid4().hex,
                    *flags,
                )

            def ack(b, claude=i == 1):
                operation(
                    "context.ack",
                    b,
                    **b["ack_data"],
                    rules="AGENTS.md+CLAUDE.md" if claude else "AGENTS.md",
                )

            ack(call("resume"))
            call("finish", "--note", "Registered")
            grant = self.access(self.current(), begin["session"])
            call("turn")
            b = call("brief", "T-001")
            self.assertTrue(b["can_claim"])
            note = b["checkpoint"]["note"] if i else grant["marker"]
            run = operation("run.claim", b, **b["claim_data"])["run"]
            ack(call("brief", "T-001"))
            self.assertEqual(self.current()["phase"], "working")
            if i < 2:
                (self.src / ("en.txt" if i else "zh.txt")).write_text(
                    "Book now" if i else "立即预约", "utf8"
                )
            call(
                "finish",
                "--task",
                "T-001",
                "--run",
                run,
                "--note",
                note,
                "--checks",
                "labels",
                "--next",
                "review",
            )
            operation(
                "run.submit" if i == 2 else "run.interrupt",
                call("brief", "T-001"),
                task="T-001",
                run=run,
                note=note,
                checks="labels",
                next="review",
            )
            self.assertEqual(self.current()["stages"][i]["summary"], "turn.record")
        result = self.current()
        self.assertEqual(result["phase"], "review", result)
        sample = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "panorama",
                    "--home",
                    str(self.home),
                    "relay",
                    "--case",
                    self.key,
                ],
                cwd=Path(__file__).resolve().parents[1],
                env={**os.environ, "TMPDIR": str(self.home.parent)},
            )
        )
        self.assertEqual(sample["case"], result)
