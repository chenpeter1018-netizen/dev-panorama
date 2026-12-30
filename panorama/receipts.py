"""Read-only evidence from the ledger. Context confirmations are separate, explicit writes."""

import json
from contextlib import closing

from .doctor import ALIASES
from .store import (
    OWNER,
    digest,
    event_list,
    one,
    pack,
    reminders,
    require,
    revision,
    rows,
)


def anchor_for(db, actor, task=None, run=None):
    if task:
        row = db.execute(
            """SELECT e.rev FROM events e JOIN tasks t ON t.id=e.task AND t.run=e.run
               JOIN runs r ON r.id=e.run AND r.session=e.actor
               WHERE t.id=? AND t.status='running' AND e.run=? AND e.actor=?
               AND e.op='run.claim' AND r.ended IS NULL""",
            (task, run, actor),
        ).fetchone()
        return row[0] if row else None
    row = db.execute(
        """SELECT rev, op FROM events WHERE actor=? AND op IN
           ('work.begin','work.stop','work.exit','turn.record','turn.auto') ORDER BY rev DESC LIMIT 1""",
        (actor,),
    ).fetchone()
    if not row or row["op"] != "work.begin":
        return None
    resolved = db.execute(
        "SELECT 1 FROM events WHERE op='turn.resolve' AND json_extract(result,'$.anchor')=?",
        (row["rev"],),
    ).fetchone()
    return None if resolved else row["rev"]


def challenge(actor, anchor, rev):
    # Revision-bound correlation, never a credential or evidence of comprehension.
    return digest(pack(["context", actor, anchor, rev]))[:20]


def confirmed(db, actor, anchor):
    return db.execute(
        """SELECT rev FROM events WHERE actor=? AND op='context.ack'
           AND json_extract(result,'$.anchor')=? AND rev>? LIMIT 1""",
        (actor, anchor, anchor),
    ).fetchone()


def offer(db, actor, result, task=None, run=None):
    anchor = anchor_for(db, actor, task, run)
    if not anchor:
        return
    prior = confirmed(db, actor, anchor)
    if prior:
        result["ack_rev"] = prior[0]
        return
    data = {"proof": challenge(actor, anchor, result["rev"])}
    if task:
        data.update(task=task, run=run)
    result["ack_data"] = data


def acknowledge(db, actor, data):
    require(data.keys() <= {"proof", "rules", "task", "run"}, "BAD_COMMAND")
    task, run = data.get("task"), data.get("run")
    if "task" in data or "run" in data:
        require(all(isinstance(v, str) and v for v in (task, run)), "BAD_COMMAND")
    anchor = anchor_for(db, actor, task, run)
    require(anchor, "NOT_CURRENT")
    require(not confirmed(db, actor, anchor), "ALREADY_ACKNOWLEDGED")
    require(
        data.get("proof") == challenge(actor, anchor, revision(db)), "STALE_CONTEXT"
    )
    rules = data.get("rules")
    require(
        rules in (None, "AGENTS.md", "CLAUDE.md", "AGENTS.md+CLAUDE.md"),
        "INVALID_RULES",
    )
    return {"task": task, "run": run, "anchor": anchor, "rules": rules}, rules or "—"


def platform(value):
    key = value.strip().casefold()
    return "Codex" if key == "codex cli" else ALIASES.get(key, key)


def receipts(store, pid, task=None, *, include_actors=False):
    """One consistent snapshot, excluding local roots, profiles, credentials and Git manifests."""
    require(task is None or (isinstance(task, str) and task), "BAD_COMMAND")
    store.project(pid)
    with closing(store.open(pid)) as db:
        db.execute("BEGIN")
        rev = revision(db)
        events = event_list(db, task)
        sessions = {
            s["id"]: s for s in rows(db, "SELECT id,platform,agent FROM sessions")
        }
        if task:
            items = [
                one(
                    db,
                    "SELECT id,title,status,grant_to,run,checkpoint FROM tasks WHERE id=?",
                    (task,),
                )
            ]
        else:
            items = rows(
                db,
                "SELECT id,title,status,grant_to,run,checkpoint FROM tasks ORDER BY position,id",
            )
        where = " WHERE task=?" if task else ""
        params = (task,) if task else ()
        runs = rows(
            db,
            "SELECT id,task,session,previous FROM runs" + where + " ORDER BY rowid",
            params,
        )
        points = {
            c["id"]: c
            for c in rows(db, "SELECT id,checks,next FROM checkpoints" + where, params)
        }
        extra = {
            r[0]: json.loads(r[1] or "{}")
            for r in db.execute(
                """SELECT rev,result FROM events WHERE op IN ('task.grant','task.recheck','turn.record',
                   'run.interrupt','run.checkpoint','run.submit')"""
                + (" AND task=?" if task else ""),
                params,
            )
        }
        if task and include_actors:
            from .workflow import task_step

            stage = task_step(db, task)
            if stage:
                items[0]["flow_paused"] = stage["paused"]
                items[0]["owner_step"] = stage["role_id"] == "@owner"
    result = project_view(pid, rev, task, items, runs, sessions, events, extra, points)
    if task and include_actors:
        result["actors"] = {e["actor"]: sessions[e["actor"]] for e in events if e["actor"] in sessions}
    return result


def project_view(pid, rev, task, items, runs, sessions, events, extra, points):
    """Join grants to the *next* claim. A grant event itself can carry the predecessor's run."""
    issues = reminders(events)
    platforms = {k: platform(v["platform"]) for k, v in sessions.items()}

    # Keep supplied display names as entered, canonicalize only when comparing.
    def worker(actor):
        return sessions.get(actor)

    def entry(e):
        data = extra.get(e["rev"], {})
        row = {
            k: e[k]
            for k in ("rev", "op", "created", "actor", "task", "run", "note", "anchor")
        }
        if e["op"] == "task.grant":
            row["target"] = worker(data.get("session"))
        if e["op"] in ("task.recheck", "run.interrupt", "run.checkpoint", "run.submit"):
            row["point"] = points.get(data.get("checkpoint"))
        if e["op"] == "turn.record":
            row.update(data.get("followup", {}))
            if isinstance(data.get("model"),str):
                row["model"] = data["model"]
            if type(data.get("tokens")) is int:
                row["tokens"] = data["tokens"]
        return row

    tasks = {
        t["id"]: dict(t, history=[], runs=[], grant=worker(t["grant_to"]))
        for t in items
    }
    by_run = {}
    for r in runs:
        info = dict(
            r,
            worker=worker(r["session"]),
            events=[],
            transfer=None,
            ack=None,
            summary=None,
        )
        by_run[r["id"]] = info
        tasks[r["task"]]["runs"].append(info)
    active, windows, turns = {}, [], {}
    grants, accepted, manual = {}, 0, 0
    for e in reversed(events):
        op, actor, tid, rid = (e[k] for k in ("op", "actor", "task", "run"))
        recovered = actor == "@local" and op in ("task.hold", "task.revoke")
        if actor not in sessions and actor != OWNER and not recovered:
            continue
        item = entry(e)
        if tid:
            t = tasks[tid]
            t["history"].append(item)
            r = by_run.get(rid)
            if op == "task.grant":
                grants[tid] = item
            elif op == "task.revoke":
                grants.pop(tid, None)
            elif op == "task.accept" and actor == OWNER:
                accepted += 1
                t["verdict"] = "accepted"
            elif op == "task.finish" and actor == OWNER:
                manual += 1
                t["verdict"] = "manual"
            if r and op not in ("task.grant", "task.revoke"):
                r["events"].append(item["rev"])
                if op == "run.claim":
                    grant = grants.pop(tid, None)
                    if grant and (grant["target"] or {}).get("id") == actor:
                        r["grant_rev"] = grant["rev"]
                    prior = by_run.get(r["previous"])
                    if (
                        prior
                        and prior["task"] == tid
                        and prior.get("claim_rev")
                        and actor == r["session"]
                    ):
                        before = prior["session"]
                        r["transfer"] = (
                            "resume"
                            if before == actor
                            else "session"
                            if platforms[before] == platforms[actor]
                            else "platform"
                        )
                        r["from"] = prior["worker"]
                    r["claim_rev"] = e["rev"]
                elif actor == r["session"]:
                    if op == "context.ack" and e["anchor"] == r.get("claim_rev"):
                        r["ack"] = item
                    elif op in ("turn.auto", "turn.record"):
                        r["summary"] = item
            if op not in ("turn.record", "turn.auto", "turn.resolve"):
                continue
        if op == "work.begin":
            win = {
                "worker": worker(actor),
                "start": item,
                "ack": None,
                "summary": None,
                "stop": None,
                "resolved": None,
            }
            windows.append(win)
            turns[e["rev"]] = win
            active[actor] = win
        elif op == "context.ack" and e["anchor"] in turns:
            turns[e["anchor"]]["ack"] = item
        elif op == "turn.resolve" and e["anchor"] in turns:
            turns[e["anchor"]]["resolved"] = item
        elif op in ("work.stop", "work.exit") and actor in active:
            # The CLI can still report after the host sends a stop. Match reminders().
            win = active[actor]
            if not win["stop"]:
                win["stop"] = item
        elif op in ("turn.record", "turn.auto"):
            win = active.get(actor)
            if win and not win["summary"]:
                win["summary"] = item
            elif not tid:
                windows.append(
                    {
                        "worker": worker(actor),
                        "start": None,
                        "ack": None,
                        "summary": item,
                        "stop": None,
                        "resolved": None,
                    }
                )

    for t in tasks.values():
        t["history"].reverse()
    return {
        "project": pid,
        "rev": rev,
        "task": task,
        "tasks": list(tasks.values()),
        "turns": windows[::-1],
        "issues": issues,
        "counts": {
            "runs": len(runs),
            "turns": len(windows),
            "issues": len(issues),
            "summaries": sum(e["op"] in ("turn.record", "turn.auto") for e in events),
            "auto": sum(e["op"] == "turn.auto" for e in events),
            "transfers": sum(r["transfer"] == "platform" for r in by_run.values()),
            "accepted": accepted,
            "manual": manual,
        },
    }
