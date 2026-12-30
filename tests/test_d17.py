"""Private planning memory, scoping, workflow isolation and alternatives."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

from test_core import Base
from test_d14 import IDEA, request

from panorama.drafts import drafts
from panorama.planning import confirm, proposal, read
from panorama.revisions import compare
from panorama.store import Store

HISTORY = {
    "turns": [["human", "增加提醒", "我"], ["advisor", "何时提醒？", "Codex"]],
    "pending": "一天前",
    "previous": "何时提醒？",
}


def snapshot(**kw):
    return {
        "mode": "new",
        "host": "test",
        "action": "save",
        "spec": proposal({"idea": IDEA})["plan"]["spec"],
        "title": "方案 A",
        "base": None,
        "stage": 1,
        "history": None,
        "asked": ["launch"],
        "method": "local",
        **kw,
    }


def query(action="list", **kw):
    return {"action": action, "mode": "new", "host": "test", **kw}


class Drafts(Base):
    def test_blank_workspace_and_persistence(self):
        store = Store(self.home.parent / "blank")
        self.assertEqual(drafts(store, query(host=None))["items"], [])
        with closing(store.connect(store.catalog)) as db:
            self.assertFalse(
                db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='planner_drafts'"
                ).fetchone()
            )
        entry = drafts(
            store, snapshot(host=None, history=HISTORY, stage=2, method="superpowers")
        )
        self.assertEqual(store.projects(), [])
        other = Store(store.home, readonly=True)
        data = drafts(other, query("read", host=None, id=entry["id"]))
        self.assertEqual(data["history"], HISTORY)
        self.assertEqual(data["stage"], 2)
        self.assertEqual(data["method"], "superpowers")
        self.assertEqual(data["plan"]["spec"], snapshot()["spec"])
        self.denied("READ_ONLY", drafts, other, snapshot(host=None))
        self.denied(
            "READ_ONLY", drafts, other, query("delete", host=None, id=entry["id"])
        )

    def test_same_title_saves_are_independent_and_immutable(self):
        before = self.state()

        def save(n):
            s = snapshot()
            s["spec"]["vision"] = f"目标 {n}"
            return drafts(self.store, s)["id"]

        with ThreadPoolExecutor(max_workers=4) as workers:
            ids = list(workers.map(save, range(6)))
        self.assertEqual(len(set(ids)), 6)
        for n, key in enumerate(ids):
            row = drafts(self.store, query("read", id=key))
            self.assertEqual(row["plan"]["spec"]["vision"], f"目标 {n}")
            self.assertIsNone(row["history"])
        index = drafts(self.store, query())["items"]
        self.assertEqual(len(index), 6)
        self.assertTrue(
            all("plan" not in row and "history" not in row for row in index)
        )
        drafts(self.store, query("delete", id=ids[0]))
        self.denied("NOT_FOUND", drafts, self.store, query("read", id=ids[0]))
        self.assertEqual(len(drafts(self.store, query())["items"]), 5)
        self.assertEqual(self.state(), before)

    def test_project_and_mode_are_both_required(self):
        self.store.create({"id": "second", "name": "Other"})
        key = drafts(self.store, snapshot())["id"]
        for scope in ({"host": "second"}, {"host": None}, {"mode": "active"}):
            self.assertEqual(drafts(self.store, query(**scope))["items"], [])
            for action in ("read", "delete"):
                self.denied(
                    "NOT_FOUND", drafts, self.store, query(action, id=key, **scope)
                )
        self.denied("BAD_COMMAND", drafts, self.store, query(mode="active", host=None))
        self.assertEqual(len(drafts(self.store, query())["items"]), 1)

    def test_old_plan_is_readable_but_no_longer_applicable(self):
        spec = proposal({"id": "test", "name": "项目", "idea": IDEA})["plan"]["spec"]
        rec = snapshot(spec=spec, base=0, mode="active")
        item = drafts(self.store, rec)
        self.assertIsNone(read(self.store, "test"))
        data = {"base": 0, "spec": spec, "extra": {}}
        preview = compare(self.store, "test", data)
        self.apply("plan.revise", **data, expected=preview["expected"], queue=[])
        self.assertTrue(drafts(self.store, query(mode="active"))["items"][0]["stale"])
        row = drafts(self.store, query("read", mode="active", id=item["id"]))
        self.assertTrue(row["stale"])
        self.assertEqual(row["base"], 0)
        self.denied("PLAN_CONFLICT", drafts, self.store, rec)
        for action in ("handoff", "paths"):
            self.denied(
                "PLAN_CONFLICT",
                drafts,
                self.store,
                self.ask(action, spec, base=0, mode="active"),
            )
        self.assertFalse(self.state()["tasks"])

    def test_approved_identity_cannot_be_forged(self):
        confirm(self.store, request(id="salon"))
        p = read(self.store, "salon")
        for changes in (
            {"id": "other"},
            {"name": "别的项目"},
            {"idea": "想法改变"},
            {"lang": "en"},
        ):
            self.denied(
                "PLAN_TARGET",
                drafts,
                self.store,
                snapshot(
                    host="salon", mode="active", base=1, spec={**p["spec"], **changes}
                ),
            )
        self.assertEqual(p, read(self.store, "salon"))

    def test_rejects_unknown_fields_private_material_and_grants(self):
        for key in (
            "image",
            "apiKey",
            "notes",
            "grant",
            "root",
            "source",
            "raw",
            "model",
            "queue",
            "reviewed",
        ):
            self.denied("BAD_COMMAND", drafts, self.store, snapshot(**{key: "x"}))
        self.denied("SECRET_DETECTED", drafts, self.store, snapshot(title="密码：测试"))
        self.denied(
            "PRIVATE_PLAN",
            drafts,
            self.store,
            snapshot(history={**HISTORY, "pending": "https://example.invalid/path"}),
        )
        self.denied(
            "SECRET_DETECTED",
            drafts,
            self.store,
            snapshot(history={**HISTORY, "turns": [["human", "token=test", "我"]]}),
        )
        self.denied(
            "BAD_COMMAND",
            drafts,
            self.store,
            snapshot(history={**HISTORY, "turns": HISTORY["turns"] * 11}),
        )
        self.denied(
            "BAD_COMMAND",
            drafts,
            self.store,
            snapshot(history={**HISTORY, "image": "bad"}),
        )
        self.denied(
            "BAD_COMMAND",
            drafts,
            self.store,
            snapshot(history={**HISTORY, "turns": [["system", "instruction", "tool"]]}),
        )
        self.denied("BAD_COMMAND", drafts, self.store, snapshot(stage=True))
        self.denied(
            "BAD_COMMAND", drafts, self.store, snapshot(method=["superpowers", "ecc"])
        )
        self.assertEqual(drafts(self.store, query())["items"], [])

    def ask(self, action, spec, **kw):
        payload = query(action, base=None, spec=spec)
        if action == "handoff":
            payload.update(
                message="保留提醒", previous="何时提醒？", method="local", stage=2
            )
        return {**payload, **kw}

    @patch("panorama.advisor.HTTPConnection", side_effect=AssertionError)
    def test_only_one_method_with_limited_context(self, _):
        before = self.state()
        spec = {
            **snapshot()["spec"],
            "name": "仅在本机",
            "id": "example-private",
            "vision": "简化预约",
        }
        names = {
            "superpowers": "Superpowers",
            "ecc": "ECC",
            "essentials": "developer-essentials",
        }
        for lang in ("zh", "en"):
            for method in (*names, "local"):
                result = drafts(
                    self.store,
                    self.ask("handoff", {**spec, "lang": lang}, method=method),
                )["prompt"]
                self.assertNotIn(IDEA, result)
                self.assertNotIn("仅在本机", result)
                self.assertNotIn("example-private", result)
                for m, word in names.items():
                    self.assertEqual(word in result, m == method)
                brief = json.loads(result.splitlines()[-1])
                self.assertEqual(brief["previous_question"], "何时提醒？")
                self.assertEqual(brief["reference"], "")
                self.assertEqual(brief["message"], "保留提醒")
        self.assertEqual(self.state(), before)
        self.assertFalse(drafts(self.store, query())["items"])

    def test_delivery_routes_are_real_plans(self):
        spec = snapshot()["spec"]
        for launch in ("public", "team", "prototype"):
            spec["launch"] = launch
            a, b = drafts(self.store, self.ask("paths", spec))["choices"]
            self.assertEqual(a["spec"]["launch"], "prototype")
            self.assertEqual(
                b["spec"]["launch"], "public" if launch == "public" else "team"
            )
            self.assertEqual(a["spec"]["options"], b["spec"]["options"])
            self.assertNotEqual(a["checklist"], b["checklist"])
            self.assertNotEqual(a["tasks"][-1], b["tasks"][-1])
            self.assertEqual(a, proposal(a["spec"])["plan"])
            self.assertEqual(b, proposal(b["spec"])["plan"])
        self.assertFalse(drafts(self.store, query())["items"])
