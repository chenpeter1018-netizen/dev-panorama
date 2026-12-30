"""D18 project preferences, permissions and per-turn evidence."""

import json
import subprocess
import sys

from test_core import A, B, Base, make_git
from test_d14 import request

from panorama.capabilities import capabilities
from panorama.guide import resume
from panorama.mcp import Tools
from panorama.planning import confirm
from panorama.store import Store


class Capabilities(Base):
    def directory(self, project="test"):
        return capabilities(Store(self.home, readonly=True), project)

    def item(self, key):
        return next(v for v in self.directory()["items"] if v["id"] == key)

    def select(self, *ids):
        return self.apply("capability.select", selected=list(ids))

    def start(self):
        self.apply("work.begin", A, note="turn")
        self.apply("context.ack", A, **resume(self.store, "test", token=A)["ack_data"])

    def test_catalog_read_only_and_cli(self):
        before = self.state()
        result = self.directory()
        self.assertEqual(result["selected"], [])
        self.assertFalse(result["checked"])
        self.assertEqual(
            [
                sum(v["kind"] == k for v in result["items"])
                for k in ("role", "skill", "plugin")
            ],
            [10, 8, 6],
        )
        self.assertTrue(self.item("brainstorming")["reason"])
        self.assertFalse(self.item("ops")["reason"])
        self.assertEqual(
            result,
            json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "panorama",
                        "--home",
                        str(self.home),
                        "-p",
                        "test",
                        "capabilities",
                    ]
                )
            ),
        )
        self.assertEqual(before, self.state())

    def test_approved_plan_only(self):
        confirm(
            self.store,
            request([], id="booking", options=["payment", "data"], launch="public"),
        )
        data = self.directory("booking")
        self.assertEqual(data["plan"]["version"], 1)
        keys = {v["id"] for v in data["items"] if v["reason"]}
        self.assertTrue({"security", "ops", "database", "qa", "designer"} <= keys)
        self.assertNotIn("brainstorming", keys)
        self.assertEqual(data["selected"], [])

    def test_conflicts_replay_and_stale(self):
        cmd = self.cmd("capability.select", selected=["qa"])
        for keys in (["unknown"], ["qa", "qa"], [[]]):
            self.denied("CAP_ID", self.select, *keys)
        for a, b in (("superpowers", "bmad"), ("ecc", "superpowers"), ("bmad", "ecc")):
            self.denied("CAP_CONFLICT", self.select, a, b)
        self.store.apply("test", cmd, web=True)
        old = self.cmd("capability.select", selected=[])
        self.select("superpowers", "qa", "essentials")
        self.assertTrue(self.store.apply("test", cmd, web=True)["replayed"])
        self.denied("STALE", self.store.apply, "test", old, web=True)
        self.denied("CAP_UNCHANGED", self.select, "qa", "essentials", "superpowers")
        self.assertEqual(
            resume(self.store, "test")["capabilities"],
            ["essentials", "qa", "superpowers"],
        )
        self.assertEqual(self.state()["tasks"], [])
        self.select()
        self.assertNotIn("capabilities", resume(self.store, "test"))

    def test_custom_ids_and_retirement(self):
        details = {
            "kind": "plugin",
            "id": "my-workflow",
            "name": "Internal team",
            "repo": "org/team",
            "workflow": True,
            "details": "Local workflow",
        }
        self.denied(
            "CAP_REPO",
            self.apply,
            "capability.add",
            **dict(details, repo="org/../evil"),
        )
        self.denied(
            "CAP_ID", self.apply, "capability.add", **dict(details, id="x" * 32)
        )
        self.denied(
            "BAD_COMMAND", self.apply, "capability.add", **dict(details, kind="skill")
        )
        self.apply("capability.add", **details)
        self.denied("CAP_CONFLICT", self.select, "my-workflow", "ecc")
        self.select("my-workflow")
        self.denied("CAP_IN_USE", self.apply, "capability.retire", id="my-workflow")
        self.select()
        self.apply("capability.retire", id="my-workflow")
        self.denied("CAP_ID", self.apply, "capability.add", **details)
        self.denied("CAP_ID", self.select, "my-workflow")
        self.denied("CAP_IN_USE", self.apply, "capability.retire", id="qa")
        self.assertEqual(len(self.directory()["items"]), 24)

    def test_local_skill_header_only(self):
        root = self.home.parent / "repo"
        make_git(root)
        self.store.bind("test", root)
        for directory, name in ((".agents", "dev-panorama"), (".claude", "another")):
            folder = root / directory / "skills/dev-panorama"
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text(f"---\nname: {name}\n---\nprivate body")
        skill = self.item("dev-panorama")
        self.assertEqual(skill["paths"], [".agents/skills/dev-panorama/SKILL.md"])
        self.assertNotIn("private body", str(skill))
        self.assertFalse(skill["enabled"] or skill["uses"] or skill["installs"])

    def test_local_install_by_client_and_project(self):
        self.store.create({"id": "other", "name": "Other"})
        self.register(A, "Codex")
        args = {
            "id": "superpowers",
            "note": "client screen",
            "client": "Codex",
            "installed": True,
        }
        self.denied("FORBIDDEN", self.apply, "capability.install", A, **args)
        self.denied("FORBIDDEN", self.apply, "capability.select", A, selected=["qa"])
        self.denied(
            "BAD_COMMAND", self.apply, "capability.install", **dict(args, id="qa")
        )
        self.apply("capability.install", **args)
        self.apply("capability.install", **dict(args, client="Claude Code"))
        self.apply("capability.install", **dict(args, installed=False))
        item = self.item("superpowers")
        self.assertTrue(item["installs"]["Claude Code"]["installed"])
        self.assertFalse(item["installs"]["Codex"]["installed"])
        self.assertFalse(item["enabled"] or item["uses"])
        self.select("superpowers")
        other = self.directory("other")
        self.assertFalse(
            other["selected"] or any(v["installs"] for v in other["items"])
        )

    def test_receipts_require_ack_checks_and_active_selection(self):
        self.register(A, "Codex")
        self.register(B, "Claude Code")
        self.select("qa")
        args = {"used": "qa", "note": "review", "checks": "passed"}
        self.denied("CAP_ACK", self.apply, "turn.record", A, **args)
        self.start()
        self.denied("CAP_ACK", self.apply, "turn.record", B, **args)
        self.denied("CAP_CHECKS", self.apply, "turn.record", A, note="check", used="qa")
        for used in ("qa,qa", "qa,frontend", "unknown"):
            self.denied(
                "CAP_INACTIVE", self.apply, "turn.record", A, **dict(args, used=used)
            )
        self.select()
        self.denied("CAP_INACTIVE", self.apply, "turn.record", A, **args)
        self.apply("turn.record", A, note="no usage")
        self.assertEqual(self.item("qa")["reports"], 0)

    def test_review_is_single_report_and_single_id(self):
        self.register(A, "Codex")
        selected = self.select("qa", "dev-panorama")
        self.start()
        use = self.apply(
            "turn.record", A, note="review", used="qa,dev-panorama", checks="validated"
        )
        self.assertEqual(use["selection_rev"], selected["rev"])
        r = self.item("qa")["uses"][0]
        self.assertEqual(
            (r["platform"], r["agent"], r["checks"]), ("Codex", "test", "validated")
        )
        self.assertIsNone(r["review"])
        review = {
            "id": "qa",
            "receipt": r["rev"],
            "passed": True,
            "note": "seen output",
        }
        self.denied("FORBIDDEN", self.apply, "capability.review", A, **review)
        self.denied(
            "BAD_COMMAND",
            self.apply,
            "capability.review",
            **dict(review, receipt=10**40),
        )
        self.denied(
            "CAP_RECEIPT", self.apply, "capability.review", **dict(review, id="backend")
        )
        self.apply("capability.review", **review)
        self.assertTrue(self.item("qa")["uses"][0]["review"]["passed"])
        self.assertIsNone(self.item("dev-panorama")["uses"][0]["review"])
        self.apply(
            "capability.review", **dict(review, passed=False, note="missing case")
        )
        self.start()
        self.apply("turn.record", A, note="retry", used="qa", checks="new result")
        self.select()
        latest, first = self.item("qa")["uses"]
        self.assertIsNone(latest["review"])
        self.assertFalse(first["review"]["passed"])
        self.assertEqual(first["selection_rev"], selected["rev"])

    def test_pinned_mcp_record(self):
        actor = self.register(A, "DeepSeek Harness")
        root = self.home.parent / "repo"
        make_git(root)
        self.store.bind("test", root)
        task = self.queue()
        self.select("qa")
        self.apply("task.grant", task=task, session=actor, scope="src")
        run = self.apply("run.claim", A, task=task)["run"]
        profiles = self.home / "profiles/test"
        profiles.mkdir(parents=True)
        (profiles / "session-author.key").write_text(A)
        reader = Tools(self.home, "test", task, "author")
        self.denied("TOOL_NOT_AVAILABLE", reader.call, "panorama_record", {})
        writer = Tools(self.home, "test", task, "author", True)
        brief = writer.call("panorama_brief", {})
        ack = writer.call("panorama_ack", dict(brief["ack_data"], request="ack"))
        args = {
            "rev": ack["rev"],
            "request": "receipt",
            "run": run,
            "note": "test",
            "checks": "passed",
            "used": "qa",
        }
        reply = writer.call("panorama_record", args)
        self.assertTrue(writer.call("panorama_record", args)["replayed"])
        self.assertEqual(reply["used"], ["qa"])
        report = self.item("qa")["uses"][0]
        self.assertEqual(
            (report["task"], report["run"], report["platform"]),
            (task, run, "DeepSeek Harness"),
        )
        self.assertEqual(self.state()["tasks"][0]["status"], "running")
