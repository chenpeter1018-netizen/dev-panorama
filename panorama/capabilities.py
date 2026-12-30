"""Local project preferences and evidence. Directory entries cannot execute code."""

import json
import re
from contextlib import closing

from .catalog import OPERATIONS, catalog, recommend
from .planning import saved, text
from .store import Problem, field, one, require, revision

KINDS = ("role", "skill", "plugin")
CLIENTS = ("Codex", "Claude Code", "DeepSeek Harness", "OpenCode", "OpenClaw", "Other")


def configuration(db):
    row = db.execute(
        "SELECT result,rev FROM events WHERE op='capability.select' ORDER BY rev DESC LIMIT 1"
    ).fetchone()
    return (json.loads(row[0])["selected"], row[1]) if row else ([], 0)


def selection(db):
    return configuration(db)[0]


def entries(db):
    items = catalog()
    for op, raw in db.execute(
        "SELECT op,result FROM events WHERE op IN ('capability.add','capability.retire') ORDER BY rev"
    ):
        out = json.loads(raw)
        if op == "capability.add":
            items[out["entry"]["id"]] = out["entry"]
        else:
            items[out["id"]]["retired"] = True
    return items


def register(data, items):
    key = field(data, "id", 40)
    require(re.fullmatch("[a-z][a-z0-9-]{1,30}", key) and key not in items, "CAP_ID")
    name = text(data, "name", 60)
    desc = text(data, "details", 220)
    kind = data["kind"]
    require(
        kind in KINDS
        and type(data["workflow"]) is bool
        and (not data["workflow"] or kind == "plugin"),
        "BAD_COMMAND",
    )
    require(
        all(
            name.casefold() != n.casefold()
            for item in items.values()
            for n in item["name"]
        ),
        "CAP_ID",
    )
    repo = field(data, "repo", 142, False)
    require(
        not repo
        or re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_][\w.-]{0,99}", repo, re.ASCII
        ),
        "CAP_REPO",
    )
    item = {
        "id": key,
        "name": [name, name],
        "details": [desc, desc],
        "kind": kind,
        "custom": True,
        "phase": "custom",
        "workflow": data["workflow"],
        "repo": repo,
    }
    return {"entry": item}, name


def reported(db, actor, data):
    """A report is attributable to a session. It is not a client telemetry signal."""
    from .receipts import anchor_for, confirmed

    require(bool(data.get("task")) == bool(data.get("run")), "BAD_COMMAND")
    anchor = anchor_for(db, actor, data.get("task"), data.get("run"))
    require(anchor and confirmed(db, actor, anchor), "CAP_ACK")
    selected, version = configuration(db)
    used = field(data, "used", 512).split(",")
    require(
        0 < len(used) <= 12
        and len(set(used)) == len(used)
        and set(used) <= set(selected),
        "CAP_INACTIVE",
    )
    require("checks" in data, "CAP_CHECKS")
    text(data, "checks", 800)
    return {"used": used, "selection_rev": version}


def change(db, op, data):
    require(set(data) == OPERATIONS[op], "BAD_COMMAND")
    items = entries(db)
    selected = selection(db)
    if op == "capability.add":
        return register(data, items)
    if op == "capability.select":
        ids = data["selected"]
        require(
            isinstance(ids, list)
            and len(ids) <= 30
            and all(
                isinstance(k, str) and k in items and not items[k].get("retired")
                for k in ids
            )
            and len(ids) == len(set(ids)),
            "CAP_ID",
        )
        require(sum(items[k]["workflow"] for k in ids) <= 1, "CAP_CONFLICT")
        require(set(ids) != set(selected), "CAP_UNCHANGED")
        return {"selected": sorted(ids)}, f"{len(selected)} → {len(ids)}"
    key = field(data, "id", 40)
    require(key in items and not items[key].get("retired"), "CAP_ID")
    if op == "capability.retire":
        require(items[key].get("custom") and key not in selected, "CAP_IN_USE")
        return {"id": key}, key
    note = text(data, "note", 360)
    if op == "capability.install":
        require(
            items[key]["kind"] != "role"
            and data["client"] in CLIENTS
            and type(data["installed"]) is bool,
            "BAD_COMMAND",
        )
        return {
            "id": key,
            "client": data["client"],
            "installed": data["installed"],
        }, f"{key} · {data['client']} · {note}"
    require(
        type(data["receipt"]) is int
        and 0 < data["receipt"] <= revision(db)
        and type(data["passed"]) is bool,
        "BAD_COMMAND",
    )
    row = one(
        db,
        "SELECT result FROM events WHERE op='turn.record' AND rev=?",
        (data["receipt"],),
    )
    require(key in json.loads(row["result"]).get("used", []), "CAP_RECEIPT")
    return {
        "id": key,
        "receipt": data["receipt"],
        "passed": data["passed"],
    }, f"{key} · r{data['receipt']} · {note}"


def evidence(db, items, *, platform=None):
    from .doctor import ALIASES
    # Show the most recent review of each distinct use, never a permanent verified flag.
    reviews = {}
    for item in items.values():
        item.update(installs={}, uses=[], reports=0)
    for row in db.execute("""SELECT e.rev,e.op,e.created,e.note,e.result,e.task,e.run,s.platform,s.agent
        FROM events e LEFT JOIN sessions s ON s.id=e.actor
        WHERE e.op IN ('capability.install','capability.review') OR
        (e.op='turn.record' AND json_type(e.result,'$.used')='array') ORDER BY e.rev DESC"""):
        event = dict(row)
        out = json.loads(event.pop("result"))
        op = event.pop("op")
        if op == "capability.install":
            items[out["id"]]["installs"].setdefault(
                out["client"], {**event, "installed": out["installed"]}
            )
        elif op == "capability.review":
            reviews.setdefault(
                (out["id"], out["receipt"]), {**event, "passed": out["passed"]}
            )
        else:
            if platform and ALIASES.get((event["platform"] or "").casefold()) != platform:
                continue
            for key in out["used"]:
                item = items[key]
                item["reports"] += 1
                if len(item["uses"]) < 8:
                    item["uses"].append(
                        {
                            **event,
                            "selection_rev": out["selection_rev"],
                            "checks": out["followup"]["checks"],
                            "review": reviews.get((key, event["rev"])),
                        }
                    )


def manifests(store, pid, items):
    """Check registered skills in two project folders only. Never evaluate a manifest."""
    from .architecture import root_for
    from .enable import guarded

    try:
        root = root_for(store, pid)
    except (Problem, OSError, RuntimeError):
        return False
    for key, item in items.items():
        if item["kind"] != "skill":
            continue
        paths = []
        for folder in (".agents/skills", ".claude/skills"):
            rel = f"{folder}/{key}/SKILL.md"
            try:
                path = guarded(root, rel)
                if not path.is_file():
                    continue
                with path.open("rb") as stream:
                    header = (
                        stream.read(4096)
                        .decode("utf-8-sig", errors="ignore")
                        .splitlines()
                    )
                if header and header[0] == "---" and "---" in header[1:]:
                    front = header[1 : header.index("---", 1)]
                    if any(
                        re.fullmatch(
                            r"""name:\s*(['"]?)""" + re.escape(key) + r"""\1\s*""", line
                        )
                        for line in front
                    ):
                        paths.append(rel)
            except (Problem, OSError, ValueError):
                continue
        item["paths"] = paths
    return True


def capabilities(store, pid):
    from .doctor import ALIASES

    store.project(pid)
    with closing(store.open(pid)) as db:
        db.execute("BEGIN")
        rev = revision(db)
        items = entries(db)
        selected = selection(db)
        evidence(db, items)
        plan = saved(db)
    spec = plan["spec"] if plan else None
    reasons = recommend(spec)
    checked = manifests(store, pid, items)
    for key, item in items.items():
        item["reason"] = reasons.get(key)
        item["enabled"] = key in selected
    return {
        "project": pid,
        "rev": rev,
        "selected": selected,
        "checked": checked,
        "plan": {"version": plan.get("version", 1), "kind": spec["kind"]}
        if plan
        else None,
        "items": [v for v in items.values() if not v.get("retired")],
        "clients": list(CLIENTS),
        "aliases": ALIASES,
    }
