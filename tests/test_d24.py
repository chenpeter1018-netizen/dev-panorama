"""Isolated history for the task report and the bilingual UI tour."""

import json

from test_core import A, B, Base, make_git

from panorama.store import Store
from panorama.task_report import generate, markdown, preview


def seed_report(store, pid, lang="zh"):
    def t(zh, en):
        return en if lang == "en" else zh

    def write(token, op, **data):
        rev = store.state(pid)["rev"]
        return store.apply(
            pid,
            {
                "op": op,
                "data": data,
                "request": f"example-{rev:04}",
                "expected_rev": rev,
            },
            web=not token,
            token=token,
        )

    task = write(
        "",
        "task.queue",
        title=t(
            "预约确认页支持中英文切换",
            "Add a language switcher to booking confirmation",
        ),
    )["task"]
    prev = {}
    for i, (token, platform, agent, note, checks, nxt) in enumerate(
        [
            (
                A,
                "Codex",
                "Studio UI",
                t(
                    "完成预约确认页布局和语言切换入口",
                    "Built the confirmation layout and language switcher",
                ),
                t("已验证桌面端布局", "Checked desktop layout"),
                t("补齐英文文案与日期格式", "Localize copy and dates"),
            ),
            (
                B,
                "DeepSeek Harness",
                "Localization",
                t("接入英文文案和本地日期格式", "Localized the copy and dates"),
                t("两种语言切换正常", "Verified both languages"),
                t("复核小屏显示", "Review narrow screens"),
            ),
            (
                "c" * 64,
                "Claude Code",
                "Mobile UX",
                t(
                    "调整手机端按钮间距，长日期自动换行",
                    "Adjusted mobile buttons and wrapped long dates",
                ),
                t("中英文各验证 3 种屏宽", "Checked three widths per language"),
                t("请确认手机端预约流程", "Review the mobile booking flow"),
            ),
        ]
    ):
        sid = write(token, "session.register", platform=platform, agent=agent)[
            "session"
        ]
        write("", "task.grant", task=task, session=sid, scope="src", **prev)

        def brief(token=token):
            return store.preflight(pid, task, token, brief=True)

        run = write(token, "run.claim", **brief()["claim_data"])["run"]
        write(
            token,
            "context.ack",
            rules="AGENTS.md+CLAUDE.md" if i == 2 else "AGENTS.md",
            **brief()["ack_data"],
        )
        if i != 1:
            write(token, "turn.record", task=task, run=run, note=note, next=nxt)
        q = write(
            token,
            "run.interrupt" if not i else "run.submit",
            task=task,
            run=run,
            note=note,
            checks=checks,
            next=nxt,
        )
        prev = {"previous": run, "checkpoint": q["checkpoint"]}
        if i == 1:
            write(
                "",
                "task.return",
                task=task,
                note=t(
                    "手机端英文日期过长，挡住确认按钮",
                    "Long English dates overlap the mobile button",
                ),
            )
    return prev["checkpoint"]


class TaskReport(Base):
    def setUp(self):
        super().setUp()
        root = self.home.parent / "repo"
        make_git(root)
        self.store.bind("test", root)

    def read(self, lang="zh"):
        return generate(Store(self.home, readonly=True), "test", "T-001", lang)

    def test_review_and_acceptance(self):
        checkpoint = seed_report(self.store, "test")
        r = self.read()
        self.assertEqual(r["phase"], "review")
        self.assertEqual(
            [x["transfer"] for x in r["runs"]], ["first", "platform", "platform"]
        )
        self.assertTrue(
            all(
                x["granted"] and x["acknowledged"] and x["rules_declared"]
                for x in r["runs"]
            )
        )
        self.assertEqual(r["runs"][1]["decision"], "task.return")
        for k, v in {
            "runs": 3,
            "executors": 3,
            "platform_changes": 2,
            "session_changes": 0,
            "returns": 1,
            "automatic": 1,
            "explicit": 2,
            "logged": 3,
            "checks": 3,
            "submissions": 2,
        }.items():
            self.assertEqual(r["metrics"][k], v, k)
        self.apply("task.accept", task="T-001", checkpoint=checkpoint)
        self.assertEqual(self.read()["phase"], "accepted")
        self.assertEqual(self.read("en")["verdict"], "Accepted by local owner")

    def test_boundaries_and_manual_close(self):
        t = self.queue()
        self.register(A, "Codex")
        self.apply("turn.record", A, task=t, note="pre-work")
        self.apply("turn.record", A, task=self.queue(), note="other task")
        self.apply("turn.record", A, note="other context")
        doc = self.read()
        self.assertEqual(doc["phase"], "queued")
        self.assertEqual(doc["metrics"]["task_notes"], 1)
        self.assertEqual(doc["metrics"]["runs"], 0)
        self.assertEqual(
            [e["event"] for e in doc["timeline"]], ["task.queue", "turn.record"]
        )
        self.assertIn("Codex", doc["timeline"][1]["actor"])
        self.apply("task.finish", task=t, note="no work requested")
        self.assertEqual(self.read()["phase"], "manual")
        self.assertNotIn("本机用户已验收", markdown(self.read()))

    def test_projection_and_read_only(self):
        seed_report(self.store, "test")
        old = self.state()
        for lang in ("zh", "en"):
            doc = self.read(lang)
            result = preview(
                self.store, {"project": "test", "task": "T-001", "lang": lang}
            )
            self.assertEqual(result, {"report": doc, "markdown": markdown(doc)})
            text = json.dumps(result, ensure_ascii=False)
            for key in (
                "T-001",
                "Studio UI",
                "Mobile UX",
                "预约确认页",
                "手机端",
                "AGENTS.md",
                "src",
                str(self.home.parent),
                old["tasks"][0]["run"],
            ):
                self.assertNotIn(key, text)
            self.assertIn("DeepSeek Harness", text)
        self.assertEqual(self.state(), old)

    def test_parameters(self):
        self.queue()
        valid = {"project": "test", "task": "T-001", "lang": "zh"}
        for item in [
            None,
            {},
            dict(valid, extra=True),
            dict(valid, task=None),
            dict(valid, lang="all"),
            dict(valid, project=[]),
        ]:
            self.denied("BAD_COMMAND", preview, self.store, item)
        self.denied("NOT_FOUND", generate, self.store, "test", "T-999", "zh")

    def test_grant_revoke_does_not_count_as_work(self):
        a = self.register(A, "Unlisted private name")
        task = self.queue()
        self.apply("task.grant", task=task, scope="src", session=a)
        self.assertEqual(self.read()["phase"], "granted")
        self.assertEqual(self.read("en")["assigned"], "Other platform · Session 01")
        self.apply("task.revoke", task=task)
        b = self.register(B, "Codex CLI")
        self.apply("task.grant", task=task, scope="src", session=b)
        self.apply("run.claim", B, task=task)
        doc = self.read("en")
        self.assertEqual(doc["runs"][0]["worker"], "Codex · Session 01")
        self.assertEqual(doc["timeline"][2]["target"], "Other platform · Session 02")
        self.assertNotIn("Unlisted", json.dumps(doc))
        self.assertEqual(doc["metrics"]["executors"], 1)
        self.assertEqual(doc["phase"], "running")

    def test_user_pause_and_missing_summary(self):
        task = self.queue()
        a = self.register(A, "Codex")
        self.apply("task.grant", task=task, scope="src", session=a)
        self.apply("run.claim", A, task=task)
        self.apply("task.hold", task=task, note="waiting for response")
        doc = self.read("en")
        self.assertEqual(doc["phase"], "paused")
        self.assertEqual(doc["metrics"]["pauses"], 1)
        self.assertEqual(doc["metrics"]["logged"], 0)
        self.assertEqual(doc["runs"][0]["log"], "Missing log")
        self.assertFalse(doc["runs"][0]["acknowledged"])

    def test_resumption_and_same_platform(self):
        task = self.queue()
        a = self.register(A, "Codex")
        b = self.register(B, "Codex CLI")
        link = {"task": task}
        for sid, token in ((a, A), (a, A), (b, B)):
            self.apply("task.grant", session=sid, scope="src", **link)
            run = self.apply("run.claim", token, **link)["run"]
            cp = self.apply(
                "run.interrupt",
                token,
                task=task,
                run=run,
                note="progress",
                checks="test",
                next="review",
            )
            link = {"task": task, "previous": run, "checkpoint": cp["checkpoint"]}
        doc = self.read()
        self.assertEqual(doc["phase"], "interrupted")
        self.assertEqual(doc["metrics"]["resumptions"], 1)
        self.assertEqual(doc["metrics"]["session_changes"], 1)
        self.assertEqual(doc["metrics"]["platform_changes"], 0)
        self.assertEqual(doc["metrics"]["executors"], 2)

    def test_workflow_owner_and_pause_override_advice(self):
        from test_d20 import OWNER

        fid = self.apply(
            "flow.save", flow=None, name="Demo", source=None, steps=[OWNER]
        )["definition"]["id"]
        self.apply("flow.bind", flow=fid, index=0, existing=None)
        self.assertEqual(self.read()["phase"], "owner")
        self.apply("flow.pause", flow=fid, note="Private pause reason")
        d = self.read("en")
        self.assertEqual(d["phase"], "workflow_paused")
        self.assertNotIn("Private", json.dumps(d))
        self.apply("flow.resume", flow=fid)
        self.assertEqual(self.read()["phase"], "owner")
