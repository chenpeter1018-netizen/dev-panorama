"""Planner previews, model boundaries and explicit task selection."""

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

from test_core import Base
from test_d14 import IDEA, request

from panorama.advisor import MAX_REPLY, conversation
from panorama.planning import confirm, proposal, read

FOCUS = {"title": "允许改约", "accept": "选择其他时段后原时段重新开放"}
REPLY = json.dumps(
    {
        "reply": "新增改约入口",
        "question": "提前几小时？",
        "suggestions": {"focus": FOCUS},
    },
    ensure_ascii=False,
)


def query(action="draft", **kwargs):
    data = {
        "action": action,
        "lang": "zh",
        "message": IDEA,
        "notes": "",
        "previous": "",
        "target": None,
        "spec": {},
    }
    if action == "draft":
        data["patch"] = {}
    return {**data, **kwargs}


@contextmanager
def endpoint(status=200, raw=None):
    posts = []

    class Stub(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            posts.append(
                (
                    self.path,
                    dict(self.headers),
                    json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
                )
            )
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "/next")
            self.end_headers()
            self.wfile.write(
                raw
                if raw is not None
                else json.dumps({"choices": [{"message": {"content": REPLY}}]}).encode()
            )

    with ThreadingHTTPServer(("127.0.0.1", 0), Stub) as server:
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield server.server_port, posts
        finally:
            server.shutdown()
            thread.join()


class Advisor(Base):
    def ask(self, *a, **kw):
        return conversation(self.store, query(*a, **kw))

    def reject(self, code, *a, **kw):
        self.denied(code, conversation, self.store, query(*a, **kw))

    @patch("panorama.advisor.HTTPConnection", side_effect=AssertionError)
    def test_local_modes_never_send_or_write(self, _):
        before = self.state()
        s = self.ask()["plan"]["spec"]
        self.assertEqual(s["kind"], "mini")
        result = self.ask(spec=s, message="公开上线，国内，加入登录和支付。不要通知。")
        spec = result["plan"]["spec"]
        self.assertEqual((spec["launch"], spec["market"]), ("public", "cn"))
        self.assertTrue({"payment", "accounts"} <= set(spec["options"]))
        self.assertNotIn("notify", spec["options"])
        self.ask("prompt", spec=spec, message="")
        self.ask("import", spec=spec, message="", reply=REPLY)
        self.assertEqual(before["rev"], self.state()["rev"])
        self.assertEqual(len(self.store.projects()), 1)

    def test_multiline_named_answers(self):
        spec = self.ask(
            message="目标用户：店主，理念：一键预约\n流程：选择服务 → 查看时段 → 预约\n名称：约好"
        )["plan"]["spec"]
        self.assertEqual(
            (spec["audience"], spec["vision"], spec["name"]),
            ("店主", "一键预约", "约好"),
        )
        self.assertEqual(spec["flow"], ["选择服务", "查看时段", "预约"])
        spec = self.ask(
            lang="en",
            message="Audience: Artists, Vision: Easy bookings\nFlow: Choose -> Submit\nPublic launch, international website without login",
        )["plan"]["spec"]
        self.assertEqual(spec["audience"], "Artists")
        self.assertEqual(spec["flow"], ["Choose", "Submit"])
        self.assertNotIn("accounts", spec["options"])

    def test_only_selected_task_after_confirmation(self):
        out = self.ask("import", reply="```json\n" + REPLY + "\n```")
        self.assertEqual(out["question"], "提前几小时？")
        plan = out["plan"]
        index = next(
            n for n, v in enumerate(plan["tasks"]) if v["title"] == FOCUS["title"]
        )
        self.assertEqual(plan["tasks"][index]["accept"], FOCUS["accept"])
        spec = {**plan["spec"], "id": "booking"}
        confirm(
            self.store,
            {"spec": spec, "expected": proposal(spec)["expected"], "queue": [index]},
        )
        tasks = self.store.state("booking")["tasks"]
        self.assertEqual(
            [(v["title"], v["status"]) for v in tasks], [(FOCUS["title"], "queued")]
        )
        self.assertEqual(read(self.store, "booking")["spec"]["focus"], FOCUS)

    def test_explicit_clear_and_value_validation(self):
        spec = self.ask(patch={"focus": FOCUS, "accent": "#AACcee"})["plan"]["spec"]
        self.assertEqual(spec["accent"], "#aaccee")
        merged = self.ask(spec=spec, message="", patch={"focus": None, "accent": None})[
            "plan"
        ]
        self.assertNotIn("focus", merged["spec"])
        self.assertNotIn("accent", merged["spec"])
        self.assertFalse(any(t["title"] == FOCUS["title"] for t in merged["tasks"]))
        for obj in (
            {"accent": "red;display:none"},
            {"focus": {"accept": "yes"}},
            {"focus": {**FOCUS, "task": "T-001"}},
        ):
            self.reject("INVALID_FIELD", patch=obj)

    def test_model_has_no_execution_or_identity_fields(self):
        for field in (
            "queue",
            "grant",
            "project",
            "id",
            "root",
            "commands",
            "accent",
            "token",
            "tasks",
            "model",
        ):
            self.reject(
                "ADVISOR_REPLY",
                "import",
                reply=json.dumps({"suggestions": {field: "x"}}),
            )
        for raw in (
            "",
            "[]",
            "```json\n{}\n```",
            REPLY + "x",
            '{"suggestions":{},"reply":[]}',
            "x" * 12001,
            '{"suggestions":{},"authorize":true}',
        ):
            self.reject("ADVISOR_REPLY", "import", reply=raw)
        self.reject("BAD_COMMAND", patch={"queue": [0]})
        self.reject("BAD_COMMAND", "model", url="https://example.invalid")

    def test_reviewed_text_is_screened(self):
        self.reject("SECRET_DETECTED", message="密码：示例口令")
        self.reject("PRIVATE_PLAN", "prompt", notes="https://example.invalid/path")
        self.reject("PRIVATE_PLAN", "prompt", previous=r"C:\Users\private")
        self.reject(
            "SECRET_DETECTED",
            "import",
            reply=json.dumps({"suggestions": {"vision": "密码：示例口令"}}),
        )
        self.reject("INVALID_FIELD", "prompt", notes="x" * 1401)

    def test_current_project_preserves_identity_and_checks_version(self):
        new = {"project": "test", "version": 0}
        out = self.ask(target=new, message="名称：错项目\n做一个预约网站")
        self.assertEqual(out["plan"]["spec"]["name"], "项目")
        confirm(self.store, request(id="sample"))
        target = {"project": "sample", "version": 1}
        old = read(self.store, "sample")
        spec = dict(out["plan"]["spec"], id="other", idea="other")
        now = self.ask(target=target, message="内部试用", spec=spec)["plan"]["spec"]
        for k in ("id", "name", "idea"):
            self.assertEqual(now[k], old["spec"][k])
        self.reject(
            "PLAN_TARGET",
            "import",
            target=target,
            reply='{"suggestions":{"name":"bad"}}',
        )
        self.reject("PLAN_CONFLICT", target={"project": "sample", "version": 0})
        self.assertEqual(old, read(self.store, "sample"))

    def test_prompt_is_limited_to_reviewed_fields(self):
        confirm(self.store, request(id="example", vision="预约产品"))
        kw = {
            "message": "两小时",
            "previous": "提前几小时？",
            "notes": "允许改约",
            "target": {"project": "example", "version": 1},
        }
        preview = self.ask("prompt", **kw)
        content = preview["prompt"]
        info = json.loads(content.splitlines()[-1])
        self.assertEqual(info["previous_question"], kw["previous"])
        self.assertEqual(info["reference"], kw["notes"])
        self.assertNotIn(IDEA, content)
        self.assertNotIn("example", content)
        self.assertNotIn("name", info["draft"])
        self.assertEqual(len(preview["reviewed"]), 64)

    def test_loopback_transport_and_changed_review(self):
        kw = {"message": "只做改约", "previous": "改约还是退费？", "notes": "示例"}
        preview = self.ask("prompt", **kw)
        with endpoint() as (port, posts):
            opts = dict(
                **kw, port=port, model="local/model:1", reviewed=preview["reviewed"]
            )
            for k in kw:
                self.reject("ADVISOR_STALE", "model", **{**opts, k: "已更改"})
            self.assertFalse(posts)
            out = self.ask("model", **opts)
            self.assertEqual(out["plan"]["spec"]["focus"], FOCUS)
            self.assertEqual(len(posts), 1)
            path, headers, payload = posts[0]
            self.assertEqual(path, "/v1/chat/completions")
            self.assertNotIn("Authorization", headers)
            self.assertEqual(
                payload["messages"], [{"role": "user", "content": preview["prompt"]}]
            )
            self.assertFalse(payload["stream"])

    def test_invalid_endpoint_and_responses(self):
        opts = {"reviewed": self.ask("prompt")["reviewed"], "model": "local"}
        for port in (80, True, 65536, "127.0.0.1"):
            self.reject("ADVISOR_MODEL", "model", port=port, **opts)
        for status, raw, code in [
            (302, None, "ADVISOR_MODEL"),
            (200, b"{}", "ADVISOR_MODEL"),
            (200, b"x" * (MAX_REPLY + 1), "ADVISOR_REPLY"),
        ]:
            with endpoint(status, raw) as (port, posts):
                self.reject(code, "model", port=port, **opts)
                self.assertEqual(len(posts), 1)
