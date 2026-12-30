"""Local project planning, from a draft to a scoped handoff."""

import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from test_core import A, Base

from panorama.enable import enable
from panorama.handoff import handoff
from panorama.mcp import Tools
from panorama.planning import confirm, proposal, read
from panorama.store import Problem, Store

IDEA = "我想开发一个宠物预约小程序，顾客选时段，门店收到通知。"


def request(queue=None, **extra):
    preview = proposal(dict(idea=IDEA, **extra))
    return {
        "spec": preview["plan"]["spec"],
        "expected": preview["expected"],
        "queue": [0, 2, 5] if queue is None else queue,
    }


class Planning(Base):
    def test_preview_can_run_with_no_home(self):
        folder = self.home.parent / "absent"
        out = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "panorama",
                    "--home",
                    str(folder),
                    "plan",
                    "--idea",
                    IDEA,
                ]
            )
        )
        self.assertFalse(folder.exists())
        self.assertEqual(out, proposal(out["plan"]["spec"]))
        plan = out["plan"]
        self.assertEqual(plan["spec"]["kind"], "mini")
        self.assertEqual(plan["spec"]["launch"], "prototype")
        self.assertIn("宠物", plan["spec"]["audience"])
        self.assertIn("时段", plan["tasks"][-2]["accept"])
        self.assertEqual([v[0] for v in plan["surfaces"]], plan["spec"]["flow"])
        self.assertNotIn("PostgreSQL", str(plan["architecture"]))

    def test_launch_changes_proposal(self):
        preview = proposal(
            {
                "idea": IDEA,
                "market": "cn",
                "launch": "public",
                "options": ["data", "payment"],
            }
        )
        self.assertIn("PostgreSQL", str(preview["plan"]["architecture"]))
        checks = str(preview["plan"]["checklist"])
        self.assertIn("备案", checks)
        self.assertIn("支付沙箱", checks)
        user = preview["plan"]["spec"]
        user.update(options=[], flow=["挑选宠物", "确认送达"], name="预约助手")
        modified = proposal(user)
        self.assertNotEqual(preview["expected"], modified["expected"])
        self.assertIn("持久化待确认", str(modified["plan"]["checklist"]))
        self.assertNotIn("支付沙箱", str(modified["plan"]["checklist"]))
        self.assertIn("确认送达", str(modified["plan"]["tasks"]))

    def test_english_skill_static_site_and_saas(self):
        plan = proposal(
            {"idea": "Build a Skill to organize Markdown files", "lang": "en"}
        )["plan"]
        self.assertEqual(plan["spec"]["kind"], "skill")
        self.assertNotIn("Domain and hosting", str(plan["checklist"]))
        self.assertIn("SKILL.md", str(plan["architecture"]))
        site = proposal(
            {
                "idea": "A public launch for a portfolio website",
                "lang": "en",
                "market": "global",
            }
        )["plan"]
        self.assertIn("Static hosting", str(site["architecture"]))
        self.assertIn("International users", str(site["checklist"]))
        self.assertEqual(
            proposal({"idea": "在线 SaaS，无需登录，不要支付"})["plan"]["spec"][
                "options"
            ],
            ["data"],
        )

    def test_mixed_language_and_secrets(self):
        for idea, kind in (
            ("做一个AI绘图App", "app"),
            ("文档整理Skill", "skill"),
            ("日志CLI工具", "cli"),
        ):
            spec = proposal({"idea": idea})["plan"]["spec"]
            self.assertEqual(spec["kind"], kind)
            self.assertEqual("ai" in spec["options"], kind == "app")
        for data in (
            {"idea": "密码：示例口令"},
            {"idea": IDEA, "id": "sk-" + "x" * 16},
            {"idea": IDEA, "name": "token＝example"},
        ):
            with self.assertRaises(Problem) as caught:
                proposal(data)
            self.assertEqual(caught.exception.code, "SECRET_DETECTED")
        self.assertEqual([v["id"] for v in self.store.projects()], ["test"])

    def test_invalid_inputs_have_no_side_effects(self):
        for args in [
            {"options": [{}]},
            {"options": ["data", "data"]},
            {"flow": ["one"]},
            {"extra": "private"},
            {"market": ["cn"]},
            {"kind": "unknown"},
            {"id": "bad id"},
            {"name": " "},
            {"vision": "https://example.test"},
            {"audience": "api_key=secret"},
        ]:
            with self.subTest(args=args), self.assertRaises(Problem):
                proposal(dict(idea=IDEA, **args))
        for selected in [[False], [-1], [0, 0], [9], [2, 1], None]:
            self.denied(
                "BAD_COMMAND", confirm, self.store, dict(request(), queue=selected)
            )
        self.denied("BAD_COMMAND", confirm, self.store, dict(request(), root="."))
        self.assertEqual(len(self.store.projects()), 1)

    def test_tamper_or_replay_does_not_duplicate(self):
        body = request(id="sample")
        self.denied(
            "PLAN_STALE",
            confirm,
            self.store,
            dict(body, spec=dict(body["spec"], launch="public")),
        )
        self.assertFalse(self.store.path("sample").exists())
        first = confirm(self.store, body)
        self.assertEqual(first["rev"], 5)
        self.denied("ID_TAKEN", confirm, self.store, body)
        snapshot = self.store.state("sample")
        self.assertEqual(snapshot["plan"], read(self.store, "sample"))
        self.assertIsNone(snapshot["project"]["root"])
        self.assertEqual(
            [q["id"] for q in snapshot["tasks"]], ["T-001", "T-002", "T-003"]
        )
        self.assertTrue(
            all(
                q["status"] == "queued" and not q["grant_to"] for q in snapshot["tasks"]
            )
        )
        self.assertEqual(snapshot["events"][-2]["op"], "plan.confirm")
        self.assertEqual(snapshot["plan"]["tasks"][5]["task"], "T-003")
        self.assertFalse(snapshot["runs"] or snapshot["sessions"])
        out = self.store.apply(
            "sample",
            {
                "op": "task.queue",
                "request": "follow",
                "expected_rev": 5,
                "data": {"title": "Later"},
            },
            web=True,
        )
        self.assertEqual(out["task"], "T-004")
        self.assertNotIn("plan", self.state())
        self.assertIsNone(read(self.store, "test"))

    def test_race_has_only_one_winner(self):
        body = request(id="sample")

        def create():
            try:
                return confirm(self.store, body)["project"]
            except Problem as exc:
                return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(
                pool.map(lambda _: create(), range(2)), ["sample", "ID_TAKEN"]
            )
        self.assertEqual(self.store.state("sample")["rev"], 5)

    def test_partial_queue_failure_rolls_back(self):
        body = request(id="sample")
        with (
            patch(
                "panorama.planning.now",
                side_effect=["one", "two", sqlite3.OperationalError("test")],
            ),
            self.assertRaises(sqlite3.OperationalError),
        ):
            confirm(self.store, body)
        self.assertNotIn("sample", [q["id"] for q in self.store.projects()])
        self.assertEqual(confirm(self.store, body)["rev"], 5)

    def test_no_selected_jobs(self):
        confirm(self.store, request([], id="sample"))
        data = self.store.state("sample")
        self.assertEqual(data["rev"], 2)
        self.assertFalse(data["tasks"])
        self.assertTrue(data["plan"]["tasks"])
        self.assertNotIn("task", data["plan"]["tasks"][0])

    def test_scoped_acceptance_and_project_handoff(self):
        confirm(self.store, request(id="sample"))
        plan = read(self.store, "sample")
        task = Tools(self.home, "sample", "T-003").call("panorama_task", {})
        self.assertEqual(task["task"]["acceptance"], plan["tasks"][5]["accept"])
        self.assertNotIn("kickoff", task)
        self.assertNotIn(IDEA, str(task))
        self.assertEqual(
            handoff(self.store, "sample", "T-003")["acceptance"],
            task["task"]["acceptance"],
        )
        self.store.apply(
            "sample",
            {
                "op": "session.register",
                "request": "a",
                "expected_rev": 5,
                "data": {"platform": "Codex", "agent": "test"},
            },
            token=A,
        )
        brief = self.store.preflight("sample", "T-003", A, brief=True)
        self.assertFalse(brief["can_claim"])
        self.assertEqual(brief["acceptance"], task["task"]["acceptance"])
        overview = Tools(self.home, "sample", with_handoff=True).call(
            "panorama_handoff", {}
        )
        self.assertEqual(overview["kickoff"]["flow"], plan["spec"]["flow"])
        self.assertNotIn(IDEA, str(overview))
        self.assertEqual(overview["architecture"]["status"], "ENABLE_FIRST")

    def test_folder_activation_preserves_existing_content(self):
        root = self.home.parent / "new"
        root.mkdir()
        (root / "AGENTS.md").write_text("Original rule", "utf8")
        (root / "README.md").write_text("Original README", "utf8")
        confirm(self.store, request(id="sample"))
        self.assertFalse((root / ".panorama").exists())
        enable(self.store, root, "sample", desktop=False, launch=False)
        self.assertEqual((root / "README.md").read_text("utf8"), "Original README")
        instructions = (root / "AGENTS.md").read_text("utf8")
        self.assertTrue(instructions.startswith("Original rule"))
        self.assertNotIn(IDEA, instructions)
        self.assertTrue((root / ".agents/skills/dev-panorama/SKILL.md").exists())
        document = (root / "ARCHITECTURE.md").read_text("utf8")
        self.assertIn("立项时的建议架构", document)
        self.assertIn("小程序", document)
        self.assertNotIn(IDEA, document)
        self.assertEqual(len(self.store.state("sample")["tasks"]), 3)
        self.assertEqual(
            read(Store(self.home, readonly=True), "sample")["spec"]["idea"], IDEA
        )
