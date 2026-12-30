"""Private, immutable planning snapshots. No project events, grants or model calls."""

import json
from contextlib import closing

from .advisor import prompt
from .planning import proposal, saved, text
from .store import field, now, pack, require, uid

SCHEMA = """CREATE TABLE IF NOT EXISTS planner_drafts(
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, mode TEXT NOT NULL,
    title TEXT NOT NULL, created TEXT NOT NULL, base INTEGER, body TEXT NOT NULL)"""
MAX_TURNS = 20
ACTIONS = {
    "list": set(),
    "read": {"id"},
    "delete": {"id"},
    "save": {"base", "spec", "title", "stage", "asked", "history", "method"},
    "paths": {"base", "spec"},
    "handoff": {"base", "spec", "method", "stage", "message", "previous"},
}
METHODS = {
    "local": (
        "只做产品策划。一次追问一个关键问题。",
        "Plan only. Ask one key question at a time.",
    ),
    "superpowers": (
        "参考 Superpowers 的 brainstorming 方法，先澄清目标和限制，对比两种可行方案、取舍及推荐理由，把结论放在 reply。只讨论，等用户确认设计。",
        "Use a Superpowers-style brainstorming approach. Clarify goals and constraints, compare two viable options and explain your recommendation in reply. Wait for design approval.",
    ),
    "essentials": (
        "从 developer-essentials 的端到端测试视角审阅主流程。只提出一个可验证的重点需求，在 focus.accept 写明前提、动作和可观察结果。",
        "Apply the developer-essentials end-to-end testing perspective to the main flow. Suggest one priority requirement with setup, action and observable outcome in focus.accept.",
    ),
    "bmad": (
        "从 BMAD Method 的产品规划视角检查目标用户和第一版范围，提出一个用户故事，在 focus.accept 写明可观察的验收条件，等用户确认。",
        "Use the BMAD Method product planning perspective. Check users and initial scope. Propose one user story with observable criteria in focus.accept and wait for confirmation.",
    ),
    "ecc": (
        "从 ECC planner 的规划视角找出第一版的前置依赖和最大风险，写入 reply，给出最小可交付范围。",
        "Use the ECC planner perspective. Identify dependencies and the top risk in reply and suggest the smallest viable scope.",
    ),
}
STAGES = (
    ("明确用户和目标", "Clarify users and goals"),
    ("比较路线和取舍", "Compare delivery options"),
    ("确定可验证的验收条件", "Define a testable outcome"),
    ("核对设计，等待用户确认", "Review the design and wait for approval"),
)


def _stage(req):
    stage, method = req["stage"], req["method"]
    require(
        type(stage) is int
        and 0 <= stage < len(STAGES)
        and isinstance(method, str)
        and method in METHODS,
        "BAD_COMMAND",
    )
    return stage, method


def _history(history):
    if history is None:
        return None
    require(
        isinstance(history, dict) and set(history) == {"turns", "previous", "pending"},
        "BAD_COMMAND",
    )
    turns = history["turns"]
    require(isinstance(turns, list) and len(turns) <= MAX_TURNS, "BAD_COMMAND")
    clean = []
    for row in turns:
        require(
            isinstance(row, list) and len(row) == 3 and row[0] in ("human", "advisor"),
            "BAD_COMMAND",
        )
        data = {"message": row[1], "label": row[2]}
        text(data, "message", 1800)
        clean.append([row[0], data["message"], text(data, "label", 120)])
    result = {"turns": clean}
    for key, limit in (("previous", 180), ("pending", 400)):
        result[key] = text(history, key, limit) if history[key] else ""
        require(isinstance(history[key], str), "BAD_COMMAND")
    return result


def _scope(store, req):
    host, mode = req["host"], req["mode"]
    require(
        mode in ("new", "active") and (host is not None or mode == "new"), "BAD_COMMAND"
    )
    project = store.project(host) if host is not None else None
    old = None
    version = None
    if mode == "active":
        with closing(store.open(host)) as db:
            old = saved(db)
        version = old.get("version", 1) if old else 0
    return project, old, version


def _plan(req, project, old, version):
    base = req["base"]
    require(
        (base is None and version is None) or (type(base) is int and base == version),
        "PLAN_CONFLICT",
    )
    plan = proposal(req["spec"])["plan"]
    spec = plan["spec"]
    if version is not None:
        require(
            spec["id"] == project["id"] and req["spec"].get("name") == project["name"],
            "PLAN_TARGET",
        )
        require(
            not old
            or (
                spec["idea"] == old["spec"]["idea"]
                and spec["lang"] == old["spec"]["lang"]
            ),
            "PLAN_TARGET",
        )
        spec["name"] = project["name"]
    return plan


def _handoff(req, spec):
    stage, method = _stage(req)
    lang = 0 if spec["lang"] == "zh" else 1
    note = text(req, "message", 400) if req["message"] != "" else ""
    last = text(req, "previous", 180) if req["previous"] != "" else ""
    intro = (
        "未确认草稿。只返回策划建议，不调用工具、读写文件、安装插件、创建任务或执行开发。方法名只描述思路，不表示已经调用插件。当前阶段为",
        "Unconfirmed draft. Return planning suggestions only. Do not use tools, access files, install plugins, create tasks or implement anything. Method names describe approaches, not plugin execution. Current step is ",
    )[lang]
    content = intro + STAGES[stage][lang] + ".\n" + METHODS[method][lang] + "\n"
    return {"prompt": content + prompt(spec, note, "", req["mode"] == "active", last)}


def _paths(spec):
    # Compare release scope without silently dropping functional requirements.
    return {
        "choices": [
            proposal({**spec, "launch": launch})["plan"]
            for launch in (
                "prototype",
                "public" if spec["launch"] == "public" else "team",
            )
        ]
    }


def drafts(store, req):
    require(isinstance(req, dict), "BAD_COMMAND")
    action = req.get("action")
    require(
        isinstance(action, str)
        and action in ACTIONS
        and set(req) == {"action", "host", "mode"} | ACTIONS[action],
        "BAD_COMMAND",
    )
    project, old, version = _scope(store, req)
    scope = (req["host"] or "", req["mode"])
    if action in ("paths", "handoff", "save"):
        spec = _plan(req, project, old, version)["spec"]
        if action == "paths":
            return _paths(spec)
        if action == "handoff":
            return _handoff(req, spec)
        stage, method = _stage(req)
        title = text(req, "title", 80)
        asked = req["asked"]
        require(
            isinstance(asked, list)
            and len(asked) <= 3
            and all(x in ("launch", "market", "options") for x in asked),
            "INVALID_FIELD",
        )
        body = pack(
            {
                "spec": spec,
                "asked": asked,
                "stage": stage,
                "method": method,
                "history": _history(req["history"]),
            }
        )
    if action in ("read", "delete"):
        key = field(req, "id", 40)
    with closing(store.connect(store.catalog)) as db:
        if action in ("save", "delete"):
            require(not store.readonly, "READ_ONLY")
            db.execute("BEGIN IMMEDIATE")
        if action == "save":
            db.execute(SCHEMA)
            key = uid("D-")
            created = now()
            db.execute(
                "INSERT INTO planner_drafts VALUES(?,?,?,?,?,?,?)",
                (key, *scope, title, created, version, body),
            )
            db.commit()
            return {"id": key, "created": created, "title": title}
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='planner_drafts'"
        ).fetchone():
            require(action == "list", "NOT_FOUND")
            return {"items": []}
        if action == "list":
            items = db.execute(
                "SELECT id,title,created,base FROM planner_drafts WHERE owner=? AND mode=? ORDER BY rowid DESC",
                scope,
            )
            return {
                "items": [
                    {**dict(row), "stale": row["base"] != version} for row in items
                ]
            }
        row = db.execute(
            "SELECT * FROM planner_drafts WHERE owner=? AND mode=? AND id=?",
            (*scope, key),
        ).fetchone()
        require(row is not None, "NOT_FOUND")
        if action == "delete":
            db.execute(
                "DELETE FROM planner_drafts WHERE owner=? AND mode=? AND id=?",
                (*scope, key),
            )
            db.commit()
            return {"deleted": key}
        data = json.loads(row["body"])
        plan = proposal(data.pop("spec"))["plan"]
        stale = row["base"] != version
        if version is not None:
            stale = stale or plan["spec"]["id"] != project["id"]
            plan["spec"]["name"] = project["name"]
        return {
            **data,
            "plan": plan,
            "id": key,
            "base": row["base"],
            "stale": stale,
            "title": row["title"],
            "created": row["created"],
        }
