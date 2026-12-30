"""Read-only handoff evidence. A UI session selection does not authenticate a worker."""

import re
from contextlib import closing

from .architecture import root_for
from .doctor import ALIASES as CLIENT_ALIASES
from .doctor import check
from .edition import DESKTOP
from .enable import MANAGED, local_wrapper, batch_wrapper
from .store import (
    Problem,
    check_claim,
    digest,
    event_list,
    inspect_scope,
    one,
    pack,
    reminders,
    require,
    revision,
)
from .workflow import task_step
from .workspace import git, overlaps

ALIASES = {**CLIENT_ALIASES, "codex cli": "Codex"}


def result(status, code, **data):
    return {"status": status, "code": code, **data}


def entry_matches(store, pid, text):
    # Old project launchers contain the original port. Never import or run the file.
    port = re.search(r"--port',\s*'(\d{1,5})'\]", text)
    return bool(
        port
        and 0 < int(port[1]) <= 65535
        and text == local_wrapper(store, pid, int(port[1]))
    )


def project_checks(store, project, client):
    pid = project["id"]
    try:
        root = root_for(store, pid)
    except (OSError, RuntimeError, Problem, ValueError):
        root = None
    head = None
    if root and project["root"]:
        try:
            head = (
                git(root, "rev-parse", "--verify", "--quiet", "HEAD", allowed=(0, 1))
                .strip()
                .decode("ascii")
            )
        except (Problem, ValueError):
            root = None
    entry = check(root, ".panorama/project.py", lambda s: entry_matches(store, pid, s))
    if DESKTOP and entry == "ready":
        entry = check(root, ".panorama/project.cmd", lambda s: s == batch_wrapper().replace("\r\n", "\n"))
    if not root:
        project_status = result(
            "stop", "root_invalid" if project["root"] else "unbound"
        )
    elif entry == "review":
        project_status = result("stop", "entry_mismatch")
    elif not project["root"]:
        project_status = result("warn", "no_git")
    elif not head:
        project_status = result("warn", "no_head")
    elif entry != "ready":
        project_status = result("warn", "entry_missing")
    else:
        project_status = result("ok", "bound")
    project_status["entry"] = entry
    paths = ["AGENTS.md"]
    if client == "Claude Code":
        paths.append("CLAUDE.md")
    fingerprints = []

    def rules_match(s):
        fingerprints.append(digest(s))
        return s.count(MANAGED) == 1

    def skill_match(s):
        fingerprints.append(digest(s))
        return "name: dev-panorama" in s.splitlines()[:8]

    files = {p: check(root, p, rules_match) for p in paths}
    if root and check(root, "AGENTS.override.md", lambda _: True) != "missing":
        files["AGENTS.md"] = "review"
    skill = ".claude" if client == "Claude Code" else ".agents"
    files["Skill"] = check(root, skill + "/skills/dev-panorama/SKILL.md", skill_match)
    if all(s == "ready" for s in files.values()):
        rules = result("ok", "files_present")
    else:
        rules = result("warn", "check_files")
    rules["files"] = files
    return project_status, rules, root, [head, *fingerprints]


def identity(db, client, session, token):
    actor = None
    if token is not None:
        from .store import Store

        actor = Store.identify(db, token)
    elif session is not None:
        actor = session
    if actor is None:
        return None, result("warn", "select_session")
    person = one(db, "SELECT platform FROM sessions WHERE id=? AND credential NOT LIKE 'archived:%'", (actor,))
    if ALIASES.get(person["platform"].strip().casefold()) != client:
        return actor, result("stop", "wrong_client")
    return actor, result("ok", "authenticated" if token else "selected")


def receipt_check(db, task):
    events = event_list(db, task)
    gaps = reminders(events)
    pending = sum(g["reason"] in ("work_pending", "waiting") for g in gaps)
    last = next(
        (e["rev"] for e in events if e["op"] in ("turn.record", "turn.auto")), None
    )
    if gaps:
        return result(
            "warn",
            "pending" if pending == len(gaps) else "gaps",
            count=len(gaps) - pending if pending < len(gaps) else pending,
            last=last,
        )
    if not last:
        return result("na", "no_history")
    return result("ok", "no_gaps", last=last)


def point_check(db, item):
    if item["status"] == "queued":
        return result("na", "first_claim")
    if item["status"] == "accepted":
        return result("na", "closed")
    if not item["checkpoint"]:
        if item["status"] == "running":
            return result("warn", "wait_checkpoint")
        return result("stop", "missing_checkpoint")
    point = db.execute(
        "SELECT task,run,snapshot FROM checkpoints WHERE id=?", (item["checkpoint"],)
    ).fetchone()
    if (
        not point
        or point["task"] != item["id"]
        or point["run"] != item["run"]
        or (item["grant_to"] and item["baseline"] != point["snapshot"])
    ):
        return result("stop", "bad_checkpoint")
    return result("ok", "checkpoint", id=item["checkpoint"])


def workspace_check(db, project, item, root):
    scope = item["scope"]
    if item["status"] == "accepted":
        return result("na", "closed"), None
    if not scope or (item["status"] == "queued" and not item["grant_to"]):
        return result("warn", "no_scope"), None
    if not root or not project["root"]:
        return result("stop", "unknown"), None
    for row in db.execute(
        "SELECT scope FROM tasks WHERE id!=? AND status IN ('running','interrupted','review')",
        (item["id"],),
    ):
        if row["scope"] and overlaps(scope, row["scope"]):
            return result("stop", "occupied"), None
    try:
        report = inspect_scope(db, project, item)
    except (Problem, OSError, ValueError, RuntimeError):
        return result("stop", "unknown"), None
    stamp = report["reviewed"]
    if report["matches"] is True:
        return result("ok", "matched"), stamp
    if item["status"] == "running":
        return result("warn", "editing"), stamp
    if report["matches"] is None:
        return result("stop", "no_baseline"), stamp
    return result("stop", "drift"), stamp


def access_check(db, project, item, actor, checks):
    status = item["status"]
    step = task_step(db, item["id"])
    if status == "accepted":
        return result("stop", "closed")
    if step and step["paused"]:
        return result("stop", "paused")
    if step and step["role_id"] == "@owner":
        return result("stop", "owner_only")
    if status == "running":
        return result("stop", "active")
    if status == "review":
        return result("stop", "review")
    if not item["grant_to"]:
        return result("warn", "grant_required")
    if not actor:
        return result("warn", "check_grantee")
    if actor != item["grant_to"]:
        return result("stop", "other_session")
    if checks["identity"]["status"] == "stop":
        return result("stop", "wrong_client")
    if any(checks[k]["status"] == "stop" for k in ("workspace", "checkpoint")):
        return result("warn", "grant_only")
    try:
        # The same live checks run again at the actual claim, under a write lock.
        check_claim(db, project, item, actor)
    except (Problem, OSError, ValueError, RuntimeError):
        return result("stop", "claim_failed")
    return result("ok", "grant_match")


def readiness(store, pid, task, client, *, token=None, session=None, web=False):
    require(
        isinstance(client, str) and client.strip().casefold() in ALIASES, "BAD_COMMAND"
    )
    client = ALIASES[client.strip().casefold()]
    require(
        task is None or (isinstance(task, str) and re.fullmatch(r"T-\d{3,}", task)),
        "BAD_COMMAND",
    )
    require(
        session is None
        or (
            web
            and isinstance(session, str)
            and re.fullmatch(r"S-[0-9a-f]{12}", session)
        ),
        "BAD_COMMAND",
    )
    require(not web or token is None, "BAD_COMMAND")
    project = store.project(pid)
    checks = {}
    stamp = None
    with closing(store.open(pid)) as db:
        db.execute("BEGIN")
        rev = revision(db)
        item = one(db, "SELECT * FROM tasks WHERE id=?", (task,)) if task else None
        actor, checks["identity"] = identity(db, client, session, token)
        checks["project"], checks["rules"], root, evidence = project_checks(
            store, project, client
        )
        checks["receipts"] = receipt_check(db, task)
        if item:
            checks["checkpoint"] = point_check(db, item)
            checks["workspace"], stamp = workspace_check(db, project, item, root)
            checks["access"] = access_check(db, project, item, actor, checks)
        else:
            checks.update(
                {
                    k: result("na", "select_task")
                    for k in ("access", "workspace", "checkpoint")
                }
            )
    with closing(store.open(pid)) as db:
        require(rev == revision(db) and project == store.project(pid), "HANDOFF_STALE")
    # A green result only covers a candidate for a claim. It never means permission to edit.
    priority = (
        "project",
        "identity",
        "access",
        "checkpoint",
        "workspace",
        "rules",
        "receipts",
    )
    issue = next(
        (
            key
            for status in ("stop", "warn")
            for key in priority
            if checks[key]["status"] == status
        ),
        None,
    )
    outcome = (
        "blocked"
        if issue and checks[issue]["status"] == "stop"
        else "review"
        if issue or not task
        else "ready"
    )
    report = {
        "project": pid,
        "rev": rev,
        "task": task,
        "client": client,
        "session": actor,
        "read_only": True,
        "outcome": outcome,
        "checks": checks,
        "next": checks[issue]["code"]
        if issue
        else "check_brief"
        if task
        else "select_task",
    }
    report["stamp"] = digest(pack([report, stamp, str(root), evidence]))
    if web:
        report["aliases"] = ALIASES
    return report
