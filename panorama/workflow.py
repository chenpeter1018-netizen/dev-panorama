"""Owner-confirmed stages. Task rows remain the only source of execution status."""

import json
from contextlib import closing

from .capabilities import CLIENTS, entries
from .planning import text
from .store import OWNER, mutate, now, one, require, revision

FIELDS = {"title": 72, "inputs": 180, "deliverable": 180, "checks": 220, "handoff": 180}
LIMIT = 12


def definition(db):
    saved = db.execute(
        "SELECT result FROM events WHERE op='flow.save' ORDER BY rev DESC LIMIT 1"
    ).fetchone()
    return json.loads(saved[0])["definition"] if saved else None


def pause_note(db, flow):
    last = db.execute(
        "SELECT op,note FROM events WHERE op IN ('flow.pause','flow.resume') AND rev>? ORDER BY rev DESC LIMIT 1",
        (flow,),
    ).fetchone()
    return last["note"] if last and last["op"] == "flow.pause" else None


def task_step(db, tid):
    """An assigned worker sees the frozen requirements for this task only."""
    from .handoff import clean

    row = db.execute(
        """SELECT e.result,e.op,t.status FROM events e JOIN tasks t ON e.task=t.id
        WHERE e.op IN ('flow.bind','flow.detach') AND e.task=? ORDER BY e.rev DESC LIMIT 1""",
        (tid,),
    ).fetchone()
    if not row or row["op"] == "flow.detach":
        return None
    out = json.loads(row["result"])
    return clean(
        {
            **out["step"],
            "number": out["index"] + 1,
            "paused": row["status"] != "accepted" and bool(pause_note(db, out["flow"])),
        }
    )


def annotate(db, tasks):
    linked = {
        r[0]
        for r in db.execute("SELECT DISTINCT task FROM events WHERE op='flow.bind'")
    }
    for task in tasks:
        if task["id"] in linked and (context := task_step(db, task["id"])):
            task["workflow_step"] = context


def ensure_open(db, tid, grant=False):
    stage = task_step(db, tid)
    require(not stage or not stage["paused"], "FLOW_PAUSED")
    require(not grant or not stage or stage["role_id"] != "@owner", "FLOW_OWNER")


def current(db):
    value = definition(db)
    if not value:
        return None
    bindings = {}
    for row in db.execute(
        """SELECT e.op,e.task,e.result,t.status,t.grant_to,t.run,t.checkpoint
                     FROM events e JOIN tasks t ON t.id=e.task
                     WHERE e.op IN ('flow.bind','flow.detach') AND e.rev>? ORDER BY e.rev""",
        (value["id"],),
    ):
        binding = dict(row)
        index = json.loads(binding.pop("result"))["index"]
        if binding.pop("op") == "flow.detach":
            bindings.pop(index, None)
        else:
            bindings[index] = binding
    steps = []
    for i, entry in enumerate(value["steps"]):
        binding = bindings.get(i, {"task": None, "status": "pending"})
        if binding["status"] == "accepted":
            finish = one(
                db,
                "SELECT op FROM events WHERE task=? AND op IN ('task.accept','task.finish') ORDER BY rev DESC LIMIT 1",
                (binding["task"],),
            )
            binding["manual"] = finish["op"] == "task.finish"
        steps.append({**entry, **binding})
    at = next((i for i, s in enumerate(steps) if s["status"] != "accepted"), len(steps))
    paused = pause_note(db, value["id"])
    if at == len(steps):
        status = "complete"
    else:
        status = "paused" if paused else steps[at]["status"]
    return {
        **value,
        "steps": steps,
        "index": at,
        "locked": len(bindings),
        "status": status,
        "pause": paused,
    }


def summary(db):
    value = current(db)
    if not value:
        return None
    at = value["index"]
    step = value["steps"][at] if at < len(value["steps"]) else None
    return {
        "name": value["name"],
        "status": value["status"],
        "completed": at,
        "total": len(value["steps"]),
        "current": step,
    }


def read(store, pid):
    store.project(pid)
    with closing(store.open(pid)) as db:
        db.execute("BEGIN")
        return {
            "project": pid,
            "rev": revision(db),
            "workflow": current(db),
            "read_only": True,
        }


def validate_step(raw, roles):
    require(
        isinstance(raw, dict) and raw.keys() == set(FIELDS) | {"role_id", "client"},
        "BAD_COMMAND",
    )
    item = {k: text(raw, k, limit) for k, limit in FIELDS.items()}
    key = raw["role_id"]
    require(
        isinstance(key, str) and key in roles and raw["client"] in (*CLIENTS, "Owner"),
        "FLOW_ROLE",
    )
    require((key == "@owner") == (raw["client"] == "Owner"), "FLOW_ROLE")
    return {**item, "role_id": key, "role_name": roles[key], "client": raw["client"]}


def save(db, data, active):
    require(data.keys() == {"flow", "name", "source", "steps"}, "BAD_COMMAND")
    name = text(data, "name", 80)
    source = data["source"]
    if source is not None:
        require(isinstance(source, str), "BAD_COMMAND")
        one(db, "SELECT id FROM tasks WHERE id=?", (source,))
    rows = data["steps"]
    require(isinstance(rows, list) and 1 <= len(rows) <= LIMIT, "FLOW_SIZE")
    old = definition(db)
    locked = 0
    if data["flow"] is None:
        require(not active or active["status"] == "complete", "FLOW_ACTIVE")
        fid = revision(db) + 1
    else:
        require(
            active
            and type(data["flow"]) is int
            and data["flow"] == active["id"]
            and active["status"] != "complete"
            and source == active["source"],
            "FLOW_LOCKED",
        )
        require(not active["pause"], "FLOW_PAUSED")
        locked = active["locked"]
        fid = active["id"]
    require(len(rows) >= locked, "FLOW_LOCKED")
    roles = {
        key: v["name"]
        for key, v in entries(db).items()
        if v["kind"] == "role" and not v.get("retired")
    }
    roles["@owner"] = ["项目负责人", "Project owner"]
    steps = []
    for i, row in enumerate(rows):
        if i < locked:
            step = old["steps"][i]
            require(
                row == {k: v for k, v in step.items() if k != "role_name"},
                "FLOW_LOCKED",
            )
        else:
            step = validate_step(row, roles)
        steps.append(step)
    value = {"id": fid, "name": name, "source": source, "steps": steps}
    require(value != old, "FLOW_UNCHANGED")
    return {"definition": value}, name


def change(db, project, actor, op, data):
    require(actor == OWNER, "FORBIDDEN")
    flow = current(db)
    if op == "flow.save":
        return save(db, data, flow)
    require(
        flow
        and flow["status"] != "complete"
        and type(data.get("flow")) is int
        and data["flow"] == flow["id"],
        "FLOW_LOCKED",
    )
    index = flow["index"]
    stage = flow["steps"][index]
    out = {"flow": flow["id"], "index": index}
    if op == "flow.detach":
        require(
            data.keys() == {"flow", "task"}
            and not flow["pause"]
            and stage["status"] == "queued"
            and not stage["grant_to"]
            and stage["task"] == data["task"],
            "FLOW_BUSY",
        )
        return {**out, "task": stage["task"]}, stage["title"]
    if op == "flow.pause":
        require(data.keys() == {"flow", "note"}, "BAD_COMMAND")
        require(
            not flow["pause"]
            and stage["status"] != "running"
            and not stage.get("grant_to"),
            "FLOW_BUSY",
        )
        return out, text(data, "note", 240)
    if op == "flow.resume":
        require(data.keys() == {"flow"} and flow["pause"], "BAD_STATE")
        return out, stage["title"]
    require(
        op == "flow.bind" and data.keys() == {"flow", "index", "existing"},
        "BAD_COMMAND",
    )
    require(not flow["pause"], "FLOW_PAUSED")
    require(
        type(data["index"]) is int and data["index"] == index and not stage["task"],
        "FLOW_LOCKED",
    )
    fixed = definition(db)["steps"][index]
    tid = data["existing"]
    if tid is None:
        title = f"{index + 1:02d} · {stage['title']}"
        added, _ = mutate(db, project, actor, "task.queue", {"title": title}, "")
        tid = added["task"]
        db.execute(
            "INSERT INTO events(op,actor,task,note,created) VALUES ('task.queue',?,?,?,?)",
            (actor, tid, title, now()),
        )
    else:
        require(isinstance(tid, str), "BAD_COMMAND")
        task = one(db, "SELECT status,grant_to FROM tasks WHERE id=?", (tid,))
        require(
            task["status"] == "queued"
            and not task["grant_to"]
            and not task_step(db, tid),
            "FLOW_BUSY",
        )
    return {**out, "task": tid, "step": fixed}, stage["title"]
