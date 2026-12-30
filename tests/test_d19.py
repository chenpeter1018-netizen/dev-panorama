"""Read-only recommendations, workflow boundaries and client-specific evidence."""

import json
import subprocess
import sys
from unittest.mock import patch

from test_core import A, B, Base, make_git
from test_d14 import request

from panorama.architecture import scan
from panorama.guide import resume
from panorama.planning import confirm
from panorama.store import Store
from panorama.team import choose, team
from panorama.versions import versions


class Suggestions(Base):
    def read(self, *args, **kw):
        return team(Store(self.home, readonly=True), "test", *args, **kw)

    def queue_title(self, title):
        return self.apply("task.queue", title=title)["task"]

    def source(self):
        root = self.home.parent / "work"
        make_git(root)
        self.store.bind("test", root)
        return root

    def install(self, key, installed=True, client="Codex"):
        return self.apply(
            "capability.install",
            id=key,
            client=client,
            installed=installed,
            note="internal evidence",
        )

    def usage(self, token):
        self.apply("work.begin", token, note="test")
        self.apply(
            "context.ack", token, **resume(self.store, "test", token=token)["ack_data"]
        )
        return self.apply(
            "turn.record",
            token,
            note="private summary",
            used="dev-panorama",
            checks="checked",
        )["rev"]

    def test_project_without_plan_and_cli(self):
        k = self.queue_title("handoff to other tools")
        before = self.state()
        self.assertEqual(self.read()["suggested"], ["product"])
        out = json.loads(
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
                    "team",
                    k,
                    "--client",
                    "DeepSeek Harness",
                ]
            )
        )
        self.assertEqual(out, self.read(k, "DeepSeek Harness"))
        self.assertEqual(out["suggested"], ["integrator", "qa"])
        self.assertTrue(out["read_only"])
        self.assertEqual(out["status"], "queued")
        self.assertEqual(before, self.state())

    def test_task_input_is_data(self):
        k = self.queue_title("订单SQL查询优化 private-task-text <script>")
        plan = self.read(k)
        self.assertEqual(plan["topic"], "database")
        self.assertEqual(plan["skill"]["id"], "sql-optimization-patterns")
        self.assertNotIn("private-task-text", str(plan))
        self.assertNotIn("<script>", str(plan))
        self.assertEqual(plan["suggested"], ["database", "qa"])
        self.assertNotIn("sql-optimization-patterns", plan["enabled"])
        self.assertTrue(all(plan["skill"]["fallback"]))

    def test_bad_requests(self):
        for bad in (True, [], "T-001/x", "", 123):
            self.denied("BAD_COMMAND", self.read, bad)
        self.denied("NOT_FOUND", self.read, "T-888")
        self.denied("BAD_COMMAND", self.read, client="CodexCLI")
        self.denied("BAD_COMMAND", self.read, refresh="true")

    def test_title_then_original_criterion_and_stage(self):
        blank = {"languages": [], "layers": {}}
        for title, criterion, status, topic, reason in [
            ("design UI", "database", "queued", "frontend", "title"),
            ("first item", "优化索引查询", "queued", "database", "criterion"),
            ("Deploy service", "UI", "interrupted", "handoff", "hold"),
            ("Deploy service", "UI", "review", "test", "review"),
            ("Fix the payment API", "", "running", "debug", "title"),
            ("Create a login page", "权限", "queued", "frontend", "title"),
            ("Outline architecture", "", "queued", "architecture", "title"),
            ("交互设计", "", "queued", "design", "title"),
            ("发布第一版", "", "queued", "release", "title"),
        ]:
            result = choose({"title": title, "status": status}, criterion, None, blank)
            self.assertEqual(result[:2], (topic, reason), title)
            self.assertLessEqual(len(result[2]), 3)
            if "payment" in title or "login" in title:
                self.assertIn("security", result[2])
        k = self.queue_title("first item")
        with patch(
            "panorama.planning.acceptance", return_value="check the CLI interface"
        ) as criteria:
            info = self.read(k)
            self.assertEqual(info["topic"], "integration")
            self.assertEqual(criteria.call_args.args[1], k)

    def test_plan_never_fabricates_stack_or_changes_selection(self):
        confirm(
            self.store,
            request([], id="shop", options=["payment", "data"], launch="public"),
        )
        before = self.store.state("shop")
        info = team(self.store, "shop")
        self.assertEqual(info["reason"], "plan")
        self.assertIn("security", info["suggested"])
        self.assertEqual(info["stack"]["source"], "none")
        self.assertEqual(info["stack"]["layers"], {})
        self.assertEqual(self.store.state("shop"), before)

    def test_cache_no_crawl_version_and_explicit_refresh(self):
        root = self.source()
        server = root / "example_server.py"
        server.write_text("import sqlite3\nfrom http.server import HTTPServer\n")
        (root / "tests").mkdir()
        (root / "tests" / "fixture.py").write_text("import flask\n")
        scan(self.store, "test", remember=True)
        with patch(
            "panorama.architecture.scan", side_effect=AssertionError("unexpected scan")
        ):
            info = self.read()
            self.assertEqual(info["stack"]["source"], "cache")
            self.assertEqual(info["stack"]["layers"]["database"], ["SQLite"])
            self.assertNotIn("Flask", str(info))
            self.assertNotIn("example_server.py", str(info))
        versions(
            self.store,
            {"project": "test", "action": "save", "name": "D01", "title": "snapshot"},
        )
        server.write_text("print('hello')\n")
        (root / "index.html").write_text("<title>Demo</title>")
        before = self.state()
        with patch(
            "panorama.architecture.scan", side_effect=AssertionError("unexpected scan")
        ):
            old = self.read()
            self.assertEqual(old["stack"]["version"], "D01")
            self.assertEqual(old["topic"], "backend")
        new = self.read(refresh=True)
        self.assertEqual(new["topic"], "frontend")
        self.assertEqual(new["stack"]["source"], "current")
        self.assertNotIn("SQLite", str(new))
        self.assertEqual(old, self.read())
        self.assertEqual(self.state(), before)

    def test_install_by_client_and_provider_is_not_skill(self):
        task = self.queue_title("优化SQL查询")
        key = "sql-optimization-patterns"
        self.install("essentials")
        first = self.read(task)
        self.assertEqual(first["skill"]["provider_status"], "installed")
        self.assertNotIn(key, first["suggested"])
        self.install(key)
        self.assertNotIn(key, self.read(task, "Claude Code")["suggested"])
        self.assertIn(key, self.read(task)["suggested"])
        self.assertNotIn("internal evidence", str(self.read(task)))
        self.install(key, False)
        self.assertEqual(self.read(task)["skill"]["status"], "removed")
        self.assertNotIn(key, self.read(task)["suggested"])
        self.install(key, client="Other")
        self.assertEqual(self.read(task, "Other")["skill"]["status"], "unknown")

    def test_skill_path_only_matters_to_its_client(self):
        root = self.source()
        folder = root / ".claude/skills/dev-panorama"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            "---\nname: dev-panorama\n---\nprivate instructions"
        )
        task = self.queue_title("工具交接")
        self.assertEqual(self.read(task, "Codex")["skill"]["status"], "unknown")
        info = self.read(task, "Claude Code")
        self.assertEqual(info["skill"]["status"], "file")
        self.assertIn("dev-panorama", info["suggested"])
        self.assertNotIn("private instructions", str(info))
        self.install("dev-panorama", False, "Claude Code")
        self.assertEqual(self.read(task, "Claude Code")["skill"]["status"], "removed")

    def test_latest_report_per_client_beyond_eight_and_removal(self):
        task = self.queue_title("工具交接")
        self.register(A, "Codex")
        self.register(B, "claude")
        self.apply("capability.select", selected=["dev-panorama", "ecc"])
        first = self.usage(A)
        self.apply(
            "capability.review",
            id="dev-panorama",
            receipt=first,
            passed=True,
            note="verified",
        )
        for _ in range(9):
            latest = self.usage(B)
        self.assertEqual(self.read(task)["skill"]["status"], "verified")
        self.assertEqual(self.read(task, "Claude Code")["skill"]["status"], "reported")
        self.apply(
            "capability.review",
            id="dev-panorama",
            receipt=latest,
            passed=False,
            note="failed",
        )
        self.assertEqual(self.read(task, "Claude Code")["skill"]["status"], "failed")
        self.assertEqual(
            self.read(task, "DeepSeek Harness")["skill"]["status"], "unknown"
        )
        self.install("dev-panorama", False)
        info = self.read(task)
        self.assertEqual(info["skill"]["status"], "removed")
        self.assertEqual(info["workflow"], "ecc")
        self.assertNotIn("ecc", info["suggested"])
        self.assertNotIn("private summary", str(info))
        self.assertNotIn("dev-panorama", info["suggested"])
        self.assertEqual(self.state()["capabilities"], ["dev-panorama", "ecc"])
