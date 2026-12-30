"""Plan revisions must not relabel or change the ownership of an execution."""

import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from test_core import A, Base, make_git
from test_d14 import request

from panorama.documents import autosync, documents
from panorama.handoff import handoff
from panorama.mcp import Tools
from panorama.planning import confirm, read
from panorama.revisions import compare, example, inspect_plan
from panorama.store import Problem, Store

IDEA = "我想开发宠物预约小程序，仅供门店测试"
EXTRA = {"title": "改约", "accept": "改约失败保留旧预约"}


class Revisions(Base):
    def draft(self, extra=None, **changes):
        current = self.state().get("plan")
        spec = (
            current["spec"] if current else {"name": "项目", "id": "test", "idea": IDEA}
        )
        return {
            "base": (current.get("version", 1) if current else 0),
            "spec": {**spec, **changes},
            "extra": extra or {},
        }

    def command(self, data=None, queue=None):
        data = data or self.draft()
        preview = compare(self.store, "test", data)
        return self.cmd(
            "plan.revise",
            **data,
            expected=preview["expected"],
            queue=preview["suggested"] if queue is None else queue,
        )

    def save(self, *args, **kwargs):
        return self.store.apply("test", self.command(*args, **kwargs), web=True)

    def test_old_project_can_start_with_no_tasks(self):
        self.queue()
        self.apply("idea.capture", title="稍后讨论")
        initial = self.state()
        data = self.draft()
        diff = compare(Store(self.home, readonly=True), "test", data)
        self.assertEqual(initial, self.state())
        self.assertEqual(diff["suggested"], [])
        self.assertEqual(inspect_plan(self.store, "test")["history"], [])
        self.assertEqual(self.save()["queued"], [])
        after = self.state()
        self.assertEqual(after["project"]["vision"], diff["plan"]["spec"]["vision"])
        self.assertEqual(after["tasks"], initial["tasks"])
        self.assertEqual(after["ideas"], initial["ideas"])
        self.assertEqual(len(self.store.projects()), 1)
        self.denied("NO_PLAN_CHANGE", self.save)
        self.assertEqual(self.save(queue=[1])["queued"], ["T-002"])
        self.assertEqual(
            [x["version"] for x in inspect_plan(self.store, "test")["history"]], [2, 1]
        )

    def test_d14_conversion_and_historical_acceptance(self):
        confirm(self.store, request(queue=[0, 3, 4], id="old"))
        v1 = read(self.store, "old")
        data = {
            "spec": dict(v1["spec"], flow=["浏览", "改约"], options=["payment"]),
            "base": 1,
            "extra": EXTRA,
        }
        diff = compare(self.store, "old", data)
        self.assertEqual(diff["retired"], ["T-001", "T-002", "T-003"])
        cmd = {
            "op": "plan.revise",
            "expected_rev": diff["rev"],
            "data": {**data, "expected": diff["expected"], "queue": diff["suggested"]},
            "request": "migrate",
        }
        self.store.apply("old", cmd, web=True)
        self.assertEqual(inspect_plan(self.store, "old", 1)["plan"], v1)
        self.assertEqual(read(self.store, "old")["version"], 2)
        tid = "T-003"
        criterion = v1["tasks"][4]["accept"]
        self.assertEqual(handoff(self.store, "old", tid)["acceptance"], criterion)
        task = Tools(self.home, "old", tid).call("panorama_task", {})
        self.assertEqual(task["task"]["acceptance"], criterion)
        self.assertNotIn(EXTRA["accept"], str(task))
        self.assertEqual(self.store.state("old")["planCriteria"][tid], criterion)
        self.assertNotIn("plan", self.state())

    def test_delta_selection_idempotency_and_immutable_history(self):
        self.save(queue=[0, 1, 4])
        data = self.draft(options=["data", "payment", "accounts"], extra=EXTRA)
        out = compare(self.store, "test", data)
        added = [out["plan"]["tasks"][n]["title"] for n in out["suggested"]]
        self.assertEqual(added, ["接入 · 登录", "接入 · 支付", "改约"])
        cmd = self.command(data, [out["suggested"][1]])
        receipt = self.store.apply("test", cmd, web=True)
        self.assertEqual(receipt["queued"], ["T-004"])
        self.assertEqual(receipt["rev"], out["rev"] + 2)
        self.assertTrue(self.store.apply("test", cmd, web=True)["replayed"])
        self.denied(
            "ID_REUSED",
            self.store.apply,
            "test",
            {**cmd, "data": {**cmd["data"], "queue": []}},
            web=True,
        )
        next_data = self.draft(vision="宠物服务升级")
        again = compare(self.store, "test", next_data)
        self.assertEqual(again["suggested"], [])
        self.assertTrue(any(j.get("task") == "T-004" for j in again["plan"]["tasks"]))
        self.save(next_data)
        self.assertEqual(len(self.state()["tasks"]), 4)
        self.assertEqual(self.state()["events"][0]["op"], "plan.revise")
        self.assertEqual(self.state()["plan"]["spec"]["vision"], "宠物服务升级")
        self.assertNotIn(
            "宠物服务升级", str(inspect_plan(self.store, "test", 1)["plan"])
        )

    def test_remove_feature_keeps_prior_criterion(self):
        self.save(queue=[4])
        old = self.state()["planCriteria"]
        self.save(self.draft(options=[]))
        self.assertIn("停用", self.state()["tasks"][-1]["title"])
        self.assertEqual(self.state()["planCriteria"]["T-001"], old["T-001"])
        self.assertEqual(compare(self.store, "test", self.draft())["suggested"], [])

    def test_owner_only_reject_tampered_or_stale_commands(self):
        self.register(A, "Codex")
        cmd = self.command(queue=[1])
        self.denied("FORBIDDEN", self.store.apply, "test", cmd, token=A)
        for key, value in [("id", "different"), ("name", "new project")]:
            self.denied(
                "PLAN_TARGET", compare, self.store, "test", self.draft(**{key: value})
            )
        self.denied(
            "PLAN_CONFLICT", compare, self.store, "test", {**self.draft(), "base": 3}
        )
        self.denied(
            "SECRET_DETECTED",
            compare,
            self.store,
            "test",
            self.draft(extra=dict(EXTRA, accept="密码：示例")),
        )
        self.denied(
            "PLAN_STALE",
            self.store.apply,
            "test",
            {**cmd, "data": {**cmd["data"], "expected": "wrong"}},
            web=True,
        )
        for queue in [[True], [-1], [0, 0], [2, 0], [99]]:
            self.denied("BAD_COMMAND", self.save, queue=queue)
        self.queue()
        self.denied("STALE", self.store.apply, "test", cmd, web=True)
        self.assertNotIn("plan", self.state())

    def test_same_title_needs_explicit_choice(self):
        self.apply("task.queue", title=EXTRA["title"])
        self.save(queue=[0])
        data = self.draft(extra=EXTRA)
        out = compare(self.store, "test", data)
        self.assertEqual(list(out["similar"].values()), ["T-001"])
        self.assertEqual(out["suggested"], [])
        self.denied("BAD_COMMAND", self.save, data, [0])
        self.save(data)
        self.denied("DUPLICATE_JOB", self.save, self.draft(extra=EXTRA))
        self.assertEqual(len(self.state()["tasks"]), 2)

    def test_rollback_including_catalog(self):
        before = self.state()
        with closing(self.store.open("test")) as db:
            db.execute("""CREATE TRIGGER fail_save BEFORE INSERT ON events WHEN new.op='plan.revise'
                BEGIN SELECT RAISE(ABORT,'forced rollback'); END;""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.save(queue=[1, 2])
        self.assertEqual(self.state(), before)
        self.assertEqual(self.store.projects()[0]["vision"], "")

    def test_concurrent_saves(self):
        commands = [self.command(self.draft(vision=v), [0]) for v in ("A", "B")]

        def execute(cmd):
            try:
                return self.store.apply("test", cmd, web=True)["version"]
            except Problem as e:
                return e.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(execute, commands)), [1, "STALE"])
        self.assertEqual(len(self.state()["tasks"]), 1)
        self.assertEqual(
            self.state()["project"]["vision"], self.state()["plan"]["spec"]["vision"]
        )

    def test_running_accepted_and_pregranted_tasks_preserved(self):
        root = self.home.parent / "repo"
        make_git(root)
        self.store.bind("test", root)
        sid = self.register(A, "Codex")
        self.save(queue=[0, 2, 3])
        self.apply("task.finish", task="T-001", note="用户已验证")
        self.apply("task.grant", task="T-002", session=sid, scope="src")
        run = self.apply("run.claim", A, task="T-002")["run"]
        self.apply(
            "run.checkpoint",
            A,
            task="T-002",
            run=run,
            note="进度",
            checks="检查",
            next="继续",
        )
        self.apply("task.grant", task="T-003", session=sid, scope=".gitignore")
        old = self.state()
        self.save(self.draft(flow=["登录", "查看新的预约"]), queue=[0, 2, 3])
        new = self.state()
        self.assertEqual(new["tasks"][:3], old["tasks"])
        self.assertEqual(new["checkpoints"], old["checkpoints"])
        self.assertEqual(new["runs"], old["runs"])
        self.assertEqual(
            [j["status"] for j in new["tasks"][:3]], ["accepted", "running", "queued"]
        )
        self.assertTrue(all(j["grant_to"] is None for j in new["tasks"][3:]))
        brief = self.store.preflight("test", "T-002", A, brief=True)
        self.assertTrue(brief["current_holder"])
        self.assertEqual(brief["acceptance"], old["planCriteria"]["T-002"])

    def test_doc_sync_and_handoff(self):
        root = self.home.parent / "repo"
        make_git(root)
        from panorama.enable import enable

        enable(self.store, root, "test", desktop=False, launch=False)
        documents(self.store, "test", "sync", "both")
        self.save()
        self.save(
            self.draft(options=["payment", "data"], launch="public", vision="新理念")
        )
        result = autosync(self.store, "test")
        self.assertIn("ARCHITECTURE.md", result["updated"])
        self.assertIn("Current plan · v2", (root / "README.md").read_text("utf8"))
        text = (root / "ARCHITECTURE.zh-CN.md").read_text("utf8")
        self.assertIn("当前建议架构", text)
        self.assertIn("PostgreSQL", text)
        self.assertNotIn(IDEA, text)
        info = Tools(self.home, "test", with_handoff=True).call("panorama_handoff", {})
        self.assertNotIn(IDEA, str(info))
        self.assertEqual(info["kickoff"]["version"], 2)
        self.assertEqual(info["kickoff"]["change"]["queued"], result_ids(self.state()))
        self.assertEqual(info["vision"], "新理念")
        sid = self.register(A, "Codex")
        tid = self.queue()
        self.apply("task.grant", task=tid, session=sid, scope="README.md")
        self.save(self.draft(vision="另一理念"))
        self.assertIn("README.md", autosync(self.store, "test")["preserved"])
        self.assertNotIn("另一理念", (root / "README.md").read_text("utf8"))
        self.assertTrue(self.store.inspect("test", tid)["matches"])

    def test_deferred_feature_remains_available(self):
        self.save(self.draft(options=["data"]))
        data = self.draft(options=["data", "payment"])
        preview = compare(self.store, "test", data)
        jobs = preview["plan"]["tasks"]
        self.assertEqual(
            [jobs[i]["feature"] for i in preview["suggested"]], ["payment"]
        )
        self.save(data)
        new = self.state()["plan"]["tasks"]
        idx = next(i for i, j in enumerate(new) if j.get("feature") == "data")
        self.assertNotIn("task", new[idx])
        self.save(queue=[idx])
        self.assertEqual(self.state()["tasks"][-1]["title"], "验证 · 保存数据")

    def test_preserve_old_name_and_long_vision(self):
        name = "My  App"
        long = "远" * 300
        spec = {"name": name, "id": "other", "idea": "这是一个网页", "vision": long}
        self.store.create({k: spec[k] for k in ("name", "id", "vision")})
        preview = compare(self.store, "other", {"spec": spec, "extra": {}, "base": 0})
        self.assertEqual(preview["plan"]["spec"]["name"], name)
        self.assertEqual(preview["plan"]["spec"]["vision"], long)

    def test_read_only_history_cli_and_example(self):
        self.save(queue=[1])
        self.save(self.draft(extra=EXTRA))
        state = self.state()

        def cli(*args):
            return json.loads(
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
                        "plan",
                        *args,
                    ]
                )
            )

        self.assertEqual(len(cli("--history")["history"]), 2)
        self.assertEqual(cli("--version", "1")["plan"]["version"], 1)
        self.assertEqual(cli()["plan"], state["plan"])
        self.denied("NOT_FOUND", inspect_plan, self.store, "test", 99)
        for lang in ["zh", "en"]:
            self.assertEqual(len(example(lang)["suggested"]), 5)
        self.assertEqual(state, self.state())


def result_ids(state):
    return [x["id"] for x in state["tasks"]]
