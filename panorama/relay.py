"""User-driven, isolated three-session relay. No model, subprocess client or real project grants."""

import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
import tempfile
from contextlib import closing
from pathlib import Path

from .doctor import HOSTS, check
from .enable import MANAGED, PORT, enable, local_wrapper
from .receipts import platform, receipts
from .store import Problem, Store, digest, now, pack, require, revision
from .workspace import check_root, git, snapshot

TASK = "T-001"
SCOPE = "src"
SUITE = "relay.sqlite3"
INITIAL = {
    "zh.txt": "预约\n",
    "en.txt": "Book\n",
    "draft.txt": "Keep this draft · 用户草稿\n",
}
FINAL = {"zh.txt": "立即预约", "en.txt": "Book now"}
ID = re.compile(r"relay-[0-9a-f]{20}")


def safe(path, *, directory=False):
    info = path.lstat()
    require(
        not stat.S_ISLNK(info.st_mode)
        and not getattr(info, "st_file_attributes", 0) & 0x400
        and (
            stat.S_ISDIR(info.st_mode)
            if directory
            else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
        ),
        "UNSAFE_PATH",
    )
    return path


def database(folder, name, *, new=False):
    safe(folder, directory=True)
    for suffix in ("", "-wal", "-shm", "-journal"):
        path = folder / (name + suffix)
        if (not suffix and not new) or os.path.lexists(path):
            safe(path)
    return folder / name


def location(case):
    require(isinstance(case, str) and ID.fullmatch(case), "BAD_COMMAND")
    return Path(tempfile.gettempdir()).resolve() / ("dev-panorama-" + case)


def open_case(meta, *, write=False):
    key = meta["id"]
    base = safe(location(key), directory=True)
    repo = safe(base / "booking", directory=True)
    safe(repo / ".git", directory=True)
    dbdir = safe(base / "memory", directory=True)
    database(dbdir, "catalog.sqlite3")
    database(dbdir, "project-" + key + ".sqlite3")
    lab = Store(dbdir, readonly=True)
    require(
        lab.project(key)["root"] == str(repo) and check_root(repo) == str(repo),
        "RELAY_WRONG_PROJECT",
    )
    if write:
        # Re-use the checked files. Do not initialize a missing replacement database.
        lab.readonly = False
    return lab, repo


def cases(store):
    path = store.home / SUITE
    if not os.path.lexists(path):
        return []
    with closing(store.connect(database(store.home, SUITE))) as db:
        return [
            dict(r)
            for r in db.execute(
                "SELECT id,first,second,created FROM cases ORDER BY rowid DESC"
            )
        ]


def lookup(store, key):
    require(isinstance(key, str) and ID.fullmatch(key), "BAD_COMMAND")
    path = database(store.home, SUITE)
    with closing(store.connect(path)) as db:
        row = db.execute("SELECT * FROM cases WHERE id=?", (key,)).fetchone()
        require(row, "NOT_FOUND")
        return dict(row)


def init_repo(store, key):
    base = location(key)
    require(not base.is_relative_to(store.home), "UNSAFE_PATH")
    base.mkdir(mode=0o700)
    repo = base / "booking"
    repo.mkdir(mode=0o700)
    git(repo, "init", "--quiet", "--template=")
    git(repo, "config", "--local", "core.excludesFile", os.devnull)
    git(
        repo,
        "-c",
        "core.hooksPath=.git/no-hooks",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "user.name=Dev Panorama",
        "-c",
        "user.email=relay@example.invalid",
        "commit",
        "--allow-empty",
        "-qm",
        "Isolated booking sample",
    )
    (repo / SCOPE).mkdir()
    for name, text in INITIAL.items():
        (repo / SCOPE / name).write_bytes(text.encode())
    lab = Store(base / "memory")
    enable(
        lab, repo, key, "Booking · 预约接力", desktop=False, launch=False, docs=False
    )
    task = lab.apply(
        key,
        {
            "op": "task.queue",
            "data": {"title": "Booking labels · 预约按钮"},
            "expected_rev": 1,
            "request": "queue",
        },
        web=True,
    )
    require(task["task"] == TASK, "CHECK_FAILED")
    manifest = {}
    initial = snapshot(repo, SCOPE, manifest=manifest)
    require(files_ok(manifest, 0), "CHECK_FAILED")
    return initial["head"]


def create(store, first, second, request, latest):
    require(not store.readonly, "READ_ONLY")
    validate_request(request)
    require(
        isinstance(first, str)
        and isinstance(second, str)
        and first in HOSTS
        and second in HOSTS
        and first != second,
        "RELAY_CLIENTS",
    )
    with closing(store.connect(database(store.home, SUITE, new=True))) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS cases(
        id TEXT PRIMARY KEY,first TEXT,second TEXT,created TEXT,request TEXT UNIQUE,head TEXT,marker TEXT)""")
        db.execute("BEGIN IMMEDIATE")
        replay = db.execute(
            "SELECT * FROM cases WHERE request=?", (request,)
        ).fetchone()
        if replay:
            require((first, second) == (replay["first"], replay["second"]), "ID_REUSED")
            return replay["id"]
        last = db.execute("SELECT id FROM cases ORDER BY rowid DESC LIMIT 1").fetchone()
        require(latest == (last[0] if last else None), "STALE")
        key = "relay-" + secrets.token_hex(10)
        head = init_repo(store, key)
        db.execute(
            "INSERT INTO cases VALUES(?,?,?,?,?,?,?)",
            (key, first, second, now(), request, head, "DP-" + secrets.token_hex(5)),
        )
        db.commit()
        return key


def validate_request(value):
    require(
        isinstance(value, str) and re.fullmatch(r"[\w.-]{1,80}", value), "BAD_COMMAND"
    )


def matches(row, values):
    if not row or row[1] is not None or not row[0]:
        return False
    return any(
        row[0].endswith(":" + hashlib.sha256(v.encode()).hexdigest()) for v in values
    )


def file_results(manifest, step):
    out = {}
    for index, (name, initial) in enumerate(INITIAL.items()):
        allowed = [initial]
        if name in FINAL and step > index:
            allowed = [FINAL[name] + end for end in ("", "\n", "\r\n")]
        out[name] = matches(manifest.get("src/" + name), allowed)
    out["only_expected"] = set(manifest) == {"src/" + n for n in INITIAL}
    return out


def files_ok(manifest, step):
    return all(file_results(manifest, step).values())


def checkpoints(lab, key, rev):
    with closing(lab.open(key)) as db:
        db.execute("BEGIN")
        require(revision(db) == rev, "STALE")
        points = {}
        for p in db.execute("SELECT * FROM checkpoints WHERE task=?", (TASK,)):
            manifest = db.execute(
                "SELECT files FROM manifests WHERE scope=? AND summary=?",
                (SCOPE, p["snapshot"]),
            ).fetchone()
            points[p["id"]] = {
                **p,
                "manifest": json.loads(manifest[0]) if manifest else {},
            }
        registrations = dict(
            db.execute("SELECT actor,rev FROM events WHERE op='session.register'")
        )
        return points, registrations


def stage_result(r, index, expected, prior, task, points, meta, registrations):
    sid = r["session"]
    end = next(
        (
            e
            for e in task["history"]
            if e["run"] == r["id"]
            and e["op"] in ("run.interrupt", "run.submit", "task.hold")
        ),
        None,
    )
    point = points.get(end["point"]["id"]) if end and end.get("point") else None
    ack = r.get("ack")
    summary = r.get("summary")
    claim = r.get("claim_rev", 0)
    rules = (
        ("AGENTS.md+CLAUDE.md",)
        if expected == "Claude Code"
        else ("AGENTS.md", "AGENTS.md+CLAUDE.md")
    )
    checks = {
        "identity": platform(r["worker"]["platform"]) == expected
        and registrations.get(sid, 0) > (prior[-1]["end"] or 0 if prior else 0),
        "grant": bool(0 < r.get("grant_rev", 0) < claim),
        "chain": (not prior and not r["previous"])
        or bool(
            prior
            and r["previous"] == prior[-1]["run"]
            and r.get("transfer") == "platform"
        ),
        "ack": bool(ack and ack["note"] in rules and ack["rev"] > claim),
        "summary": bool(
            summary
            and summary["rev"] > claim
            and (not end or summary["rev"] < end["rev"])
        ),
        "point": bool(
            point
            and point["actor"] == sid
            and point["run"] == r["id"]
            and end["actor"] == sid
            and end["op"] == ("run.submit" if index == 2 else "run.interrupt")
            and ack
            and ack["rev"] < end["rev"]
        ),
        "marker": bool(
            point
            and re.search(
                r"(?<![0-9A-Za-z_-])"
                + re.escape(meta["marker"])
                + r"(?![0-9A-Za-z_-])",
                point["note"],
            )
        ),
        "files": bool(
            point
            and files_ok(point["manifest"], index + 1)
            and json.loads(point["snapshot"])["head"] == meta["head"]
        ),
    }
    if index and point:
        previous = points.get(prior[-1]["checkpoint"])
        checks["files"] = bool(
            checks["files"]
            and previous
            and (
                point["snapshot"] == previous["snapshot"]
                if index == 2
                else point["manifest"].get("src/zh.txt")
                == previous["manifest"].get("src/zh.txt")
            )
        )
    return {
        "client": expected,
        "reported": platform(r["worker"]["platform"])
        if platform(r["worker"]["platform"]) in HOSTS
        else None,
        "grant_rev": r.get("grant_rev"),
        "summary_rev": summary["rev"] if summary else None,
        "run": r["id"],
        "session": sid,
        "checks": checks,
        "held": bool(end and end["op"] == "task.hold"),
        "claim": claim,
        "ack": ack["rev"] if ack else None,
        "summary": summary["op"] if summary else None,
        "checkpoint": point["id"] if point else None,
        "end": end["rev"] if end else None,
        "state": ("verified" if all(checks.values()) else "incomplete")
        if end
        else "running",
    }


def evaluate(lab, repo, meta):
    key = meta["id"]
    expected = [meta["first"], meta["second"], meta["first"]]
    trace = receipts(lab, key)
    state = lab.state(key)
    require(state["rev"] == trace["rev"], "STALE")
    require(
        len(trace["tasks"]) == 1 and trace["tasks"][0]["id"] == TASK,
        "RELAY_WRONG_PROJECT",
    )
    task = trace["tasks"][0]
    q = state["tasks"][0]
    points, registrations = checkpoints(lab, key, state["rev"])
    stages = []
    for i, r in enumerate(task["runs"][:3]):
        stages.append(
            stage_result(r, i, expected[i], stages, task, points, meta, registrations)
        )
    completed = sum(s["state"] == "verified" for s in stages)
    index = min(completed, 2)
    client = expected[index]
    ended = q["status"] in ("review", "accepted")
    current = stages[-1] if stages else None
    manifest = {}
    snap = snapshot(repo, SCOPE, manifest=manifest)
    outputs = file_results(manifest, len(stages))
    after = file_results(manifest, index + 1)
    changed = q["status"] == "running"
    files = after if changed else outputs
    editable = ("zh.txt", "en.txt", None)[index] if changed else None
    # Only the current label can differ while an edit is in progress.
    if changed and index and len(stages) > index:
        prior = points.get(stages[index - 1]["checkpoint"])
        if prior:
            for name in INITIAL:
                path = "src/" + name
                if name != editable and manifest.get(path) != prior["manifest"].get(
                    path
                ):
                    files[name] = False
    for n in INITIAL:
        path = repo / SCOPE / n
        if os.path.lexists(path):
            safe(path)
    require(len(list((repo / SCOPE).iterdir())) == len(manifest), "RELAY_FILES")
    files["head"] = meta["head"] == snap["head"]
    entry = (
        check(
            repo,
            ".panorama/project.py",
            lambda s: (
                s
                in (
                    local_wrapper(lab, key, PORT),
                    local_wrapper(lab, key, 19452),
                    local_wrapper(lab, key, 19451),
                    local_wrapper(lab, key, 19450),
                    local_wrapper(lab, key, 19449),
                    local_wrapper(lab, key, 19448),
                    local_wrapper(lab, key, 19447),
                    local_wrapper(lab, key, 19446),
                    local_wrapper(lab, key, 19445),
                )
            ),
        )
        == "ready"
    )
    skill = (
        Path(__file__).resolve().parents[1] / "skills/dev-panorama/SKILL.md"
    ).read_text("utf8")

    # D22 and D23 cases used an earlier managed skill. Match its exact normalized content.
    def matches_skill(text):
        return text == skill or hashlib.sha256(text.encode()).hexdigest() in (
            "e3e147d172d20d1c6eaf66f1c1de5296d9c26bafcfe61db87beda658291a576a",
            "4689e85f0e2f01cd41ae6f55e8db19481c8fb2cb775ed6eb8d3996d64c594606",
        )

    rules = (
        all(
            check(repo, p, lambda s: s == MANAGED + "\n") == "ready"
            for p in ("AGENTS.md", "CLAUDE.md")
        )
        and all(
            check(repo, folder + "/skills/dev-panorama/SKILL.md", matches_skill)
            == "ready"
            for folder in (".agents", ".claude")
        )
        and not os.path.lexists(repo / "AGENTS.override.md")
    )
    last_end = max((s["end"] or 0 for s in stages), default=0)
    candidates = [
        s["id"]
        for s in state["sessions"]
        if registrations.get(s["id"], 0) > last_end
        and platform(s["platform"]) == client
    ]
    grant = q["grant_to"]
    previous = points.get(q["checkpoint"])
    baseline = q["baseline"] or (json.loads(previous["snapshot"]) if previous else None)
    reason = None
    if not entry or not rules:
        reason = "rules"
    elif (
        len(task["runs"]) > 3
        or q["scope"] not in (None, SCOPE)
        or q["status"] == "accepted"
        or (completed == 3 and not ended)
    ):
        reason = "chain"
    elif not files["head"] or not files["draft.txt"] or not files["only_expected"]:
        reason = "files"
    elif changed and any(not files[name] for name in INITIAL if name != editable):
        reason = "drift"
    elif any(s["state"] == "incomplete" for s in stages):
        reason = "evidence"
    elif any(s["state"] == "running" for s in stages[:-1]) or (
        current and current["state"] == "running" and not changed
    ):
        reason = "chain"
    elif changed and (
        not current
        or not all(current["checks"][k] for k in ("identity", "chain", "grant"))
    ):
        reason = "identity"
    elif not changed and (
        not all(outputs.values()) or (baseline is not None and baseline != snap)
    ):
        reason = "drift"
    elif grant and grant not in candidates:
        reason = "identity"
    elif ended and completed != 3:
        reason = "evidence"
    elif ended and trace["issues"]:
        reason = "receipts"
    if reason:
        phase = "blocked"
    elif ended:
        phase = "review"
    elif changed:
        phase = "working"
    elif grant:
        phase = "granted"
    elif candidates:
        phase = "authorize"
    else:
        phase = "join"
    while len(stages) < 3:
        stages.append({"client": expected[len(stages)], "state": "pending"})
    with closing(lab.open(key)) as db:
        require(revision(db) == state["rev"], "STALE")
    result = {
        "id": key,
        "task": TASK,
        "rev": state["rev"],
        "folder": str(repo),
        "clients": expected,
        "stages": stages,
        "phase": phase,
        "reason": reason,
        "index": index,
        "completed": completed,
        "sessions": candidates if not ended else [],
        "grant": grant,
        "files": files,
        "rules": rules,
        "entry": entry,
        "scope": SCOPE,
        "issues": len(trace["issues"]),
        "pending_logs": sum(
            row["reason"] in ("waiting", "work_pending") for row in trace["issues"]
        ),
        "status": q["status"],
        "transfers": trace["counts"]["transfers"],
    }
    if phase in ("working", "granted") and index == 0:
        result["marker"] = meta["marker"]
    result["stamp"] = digest(pack([result, snap]))
    return result


def report(store, key=None):
    history = cases(store)
    key = key if key is not None else history[0]["id"] if history else None
    data = {"cases": history, "clients": list(HOSTS), "case": None, "read_only": True}
    if key is None:
        return data
    require(any(e["id"] == key for e in history), "NOT_FOUND")
    meta = lookup(store, key)
    try:
        lab, repo = open_case(meta)
        data["case"] = evaluate(lab, repo, meta)
    except (
        Problem,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        sqlite3.Error,
        RuntimeError,
    ) as exc:
        if isinstance(exc, Problem) and exc.code == "STALE":
            raise
        data["case"] = {
            "id": key,
            "phase": "unavailable",
            "reason": exc.code if isinstance(exc, Problem) else "RELAY_MISSING",
        }
    return data


def authorize(store, body):
    require(not store.readonly, "READ_ONLY")
    key = body["id"]
    meta = lookup(store, key)
    lab, repo = open_case(meta)
    current = evaluate(lab, repo, meta)
    validate_request(body["request"])
    require(
        type(body["rev"]) is int
        and body["rev"] == current["rev"]
        and current["stamp"] == body["stamp"],
        "STALE",
    )
    data = {"task": TASK}
    if body["action"] == "revoke":
        require(current["grant"] and body["session"] == current["grant"], "BAD_STATE")
        op = "task.revoke"
    else:
        require(
            current["phase"] == "authorize" and body["session"] in current["sessions"],
            "BAD_STATE",
        )
        op = "task.grant"
        data.update(scope=SCOPE, session=body["session"])
        if current["index"]:
            prior = current["stages"][current["index"] - 1]
            data.update(previous=prior["run"], checkpoint=prior["checkpoint"])
    writable, _ = open_case(meta, write=True)
    writable.apply(
        key,
        {
            "op": op,
            "data": data,
            "request": "relay-" + body["request"],
            "expected_rev": current["rev"],
        },
        web=True,
    )
    return key


def handle(store, body):
    require(isinstance(body, dict), "BAD_COMMAND")
    action = body.get("action")
    if action == "status":
        require(set(body) <= {"action", "id"}, "BAD_COMMAND")
        return report(store, body.get("id"))
    if action == "create":
        require(
            set(body) == {"action", "first", "second", "request", "latest"},
            "BAD_COMMAND",
        )
        key = create(
            store, body["first"], body["second"], body["request"], body["latest"]
        )
    else:
        require(
            action in ("grant", "revoke")
            and set(body) == {"action", "id", "session", "rev", "stamp", "request"},
            "BAD_COMMAND",
        )
        key = authorize(store, body)
    return report(store, key)
