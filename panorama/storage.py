"""Owner-only data center. Web paths always originate from a native picker."""

import json
import re
import secrets
import subprocess
import sys
from pathlib import Path
from threading import Lock
from time import monotonic

from . import backup
from .edition import DESKTOP, picker
from .enable import batch_wrapper, PORT, choose_directory, desktop_shortcut, guarded
from .readiness import entry_matches
from .store import Problem, Store, now, require, slug


def choose_backup():
    if DESKTOP:
        return Path(picker('open'))
    script = """import json,tkinter as tk
from tkinter import filedialog
root=tk.Tk()
root.withdraw()
root.attributes('-topmost',True)
print(json.dumps(filedialog.askopenfilename(parent=root, title='Dev Panorama · 选择备份 / Choose backup',filetypes=[('Dev Panorama','*.dpbackup')])))
root.destroy()"""
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-c", script],
            capture_output=True,
            timeout=180,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        require(proc.returncode == 0, "PICKER_UNAVAILABLE")
        path = json.loads(proc.stdout)
        require(path, "CANCELLED")
        return Path(path)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        raise Problem("PICKER_UNAVAILABLE") from exc


def previous(path, current):
    base = Path(path).absolute()
    require(base.is_dir() and base.resolve() == base, "UNSAFE_PATH")
    candidates = [base, base / "local", base / ".panorama" / "local"]
    matches = [
        p for p in candidates if (p / "catalog.sqlite3").is_file() and p.resolve() == p
    ]
    require(len(matches) == 1, "OLD_HOME_MISSING")
    home = matches[0]
    require(home != Path(current).resolve(), "SAME_HOME")
    backup.regular(home / "catalog.sqlite3")
    return Store(home, readonly=True)


def identify_version(home):
    # Label only. Never import or execute the previous installation.
    if home.name == "local" and home.parent.name == ".panorama":
        path = home.parents[1] / "panorama" / "__init__.py"
        if path.is_file() and path.resolve() == path and path.stat().st_size < 4096:
            match = re.match(rb'"""Dev Panorama (D[0-9]+)\.', path.read_bytes())
            if match:
                return match[1].decode("ascii")
    return None


def inventory(store):
    with backup.valid_input(), backup.reader(store.catalog) as db:
        require(backup.exists(db, "projects"), "OLD_HOME_MISSING")
        projects = []
        for row in db.execute("SELECT id,name FROM projects ORDER BY created,id"):
            projects.append({"id": slug(row["id"]), "name": row["name"]})
        count = (
            db.execute("SELECT COUNT(*) FROM planner_drafts WHERE owner=''").fetchone()[
                0
            ]
            if backup.exists(db, "planner_drafts")
            else 0
        )
    return {
        "home": str(store.home),
        "projects": projects,
        "drafts": count,
        "version": identify_version(store.home),
    }


def status(store, pid, port=PORT):
    result = inventory(store)
    result["port"] = port
    if pid is None:
        return result
    project = store.project(pid)
    with backup.reader(store.catalog) as db:
        bound = (
            db.execute("SELECT folder FROM enabled WHERE id=?", (pid,)).fetchone()
            if backup.exists(db, "enabled")
            else None
        )
    folder = bound[0] if bound else project["root"]
    entry = "detached"
    if folder:
        entry = "missing"
        try:
            root = Path(folder)
            if root.is_dir() and root.resolve() == root:
                path = guarded(root, ".panorama/project.py")
                if path.is_file():
                    entry = (
                        "ready"
                        if entry_matches(store, pid, path.read_text("utf8"))
                        else "different"
                    )
                else:
                    entry = "not-enabled" if not bound else "missing"
                if DESKTOP and entry == "ready":
                    cmd = guarded(root, ".panorama/project.cmd")
                    if not cmd.is_file():
                        entry = "missing"
                    elif cmd.read_bytes() != batch_wrapper().encode():
                        entry = "different"
        except (OSError, ValueError, Problem):
            entry = "unknown"
    with backup.reader(store.path(pid)) as db:
        counts = {
            k: db.execute(f"SELECT COUNT(*) FROM {k}").fetchone()[0]
            if backup.exists(db, k)
            else 0
            for k in ("tasks", "ideas", "knowledge", "milestones", "events","local_records")
        }
        rev = db.execute("SELECT max(rev) FROM events").fetchone()[0]
        restored = (
            db.execute("SELECT 1 FROM events WHERE op='project.restore'").fetchone()
            is not None
        )
    return {
        **result,
        "current": {
            "id": pid,
            "name": project["name"],
            "folder": folder,
            "entry": entry,
            "counts": counts,
            "rev": rev,
            "restored": restored,
            "shortcut": desktop_shortcut(store, pid, port, inspect_only=True),
        },
    }


class DataCenter:
    """One-time, expiring selections. Never accept a path or a target binding over HTTP."""

    def __init__(self, store, port):
        self.store = store
        self.port = port
        self.picks = {}
        self.lock = Lock()

    def ticket(self, kind, *args):
        with self.lock:
            key = secrets.token_urlsafe(20)
            if len(self.picks) >= 32:
                self.picks.pop(next(iter(self.picks)))
            self.picks[key] = (monotonic() + 600, kind, args)
            return key

    def take(self, key, kind):
        require(isinstance(key, str), "BAD_COMMAND")
        with self.lock:
            item = self.picks.get(key)
            require(
                item and item[0] > monotonic() and item[1] == kind, "SELECTION_EXPIRED"
            )
            if kind == "restore":
                self.picks.pop(key)
            return item[2]

    def handle(self, body):
        fields = {
            "status": {"project"},
            "backup": {"project"},
            "older": set(),
            "select": {"ticket", "project"},
            "open": set(),
            "restore": {"ticket", "target"},
        }
        op = body.get("action")
        require(
            isinstance(op, str)
            and op in fields
            and set(body) == fields[op] | {"action"},
            "BAD_COMMAND",
        )
        pid = body.get("project")
        if pid is not None:
            slug(pid)
        if op == "status":
            return status(self.store, pid, self.port)
        require(not self.store.readonly, "READ_ONLY")
        if op == "backup":
            dest = (
                Path(choose_directory("Dev Panorama · 选择备份保存位置 / Save backup to folder", purpose="save"))
                / f"{pid or 'drafts'}-{now()[:19].replace(':', '')}-{secrets.token_hex(3)}.dpbackup"
            )
            return backup.export(self.store, pid, dest)
        if op == "older":
            source = previous(choose_directory("Dev Panorama · 选择旧版目录 / Select previous app folder", purpose="older"), self.store.home)
            return {**inventory(source), "ticket": self.ticket("old", source.home)}
        if op == "open":
            path = choose_backup()
            info = backup.scan(backup.file_records(path))
            return {
                **info,
                "ticket": self.ticket(
                    "restore", "file", path, None, info["fingerprint"]
                ),
            }
        if op == "select":
            (home,) = self.take(body["ticket"], "old")
            source = previous(home, self.store.home)
            info = backup.scan(backup.project_records(source, pid))
            return {
                **info,
                "ticket": self.ticket("restore", "old", home, pid, info["fingerprint"]),
            }
        kind, path, pid, expected = self.take(body["ticket"], "restore")
        records = (
            backup.file_records(path)
            if kind == "file"
            else backup.project_records(previous(path, self.store.home), pid)
        )
        return backup.restore(self.store, records, body["target"], expected)


def add_commands(sub):
    parser = sub.add_parser("storage", help="Local owner backup and upgrade tools")
    actions = parser.add_subparsers(dest="operation", required=True)
    actions.add_parser("status").add_argument("--id")
    actions.add_parser("older").add_argument("directory")
    export = actions.add_parser("backup")
    group = export.add_mutually_exclusive_group(required=True)
    group.add_argument("--id")
    group.add_argument("--drafts", action="store_true")
    export.add_argument("--output", required=True)
    for operation in ("preview", "restore"):
        cmd = actions.add_parser(operation)
        source = cmd.add_mutually_exclusive_group(required=True)
        source.add_argument("--file")
        source.add_argument("--older")
        scope = cmd.add_mutually_exclusive_group()
        scope.add_argument("--id")
        scope.add_argument("--drafts", action="store_true")
        if operation == "restore":
            cmd.add_argument("--expected", required=True)
            cmd.add_argument("--as", dest="target")


def command(args):
    require(not args.project and not args.profile, "FORBIDDEN")
    op = args.operation
    if op == "status":
        return status(Store(args.home, readonly=True), args.id)
    if op == "older":
        return inventory(previous(args.directory, args.home))
    if op == "backup":
        return backup.export(Store(args.home, readonly=True), args.id, args.output)
    if args.file:
        require(not args.id and not args.drafts, "BAD_COMMAND")
        records = backup.file_records(Path(args.file))
    else:
        require(args.id or args.drafts, "BAD_COMMAND")
        records = backup.project_records(previous(args.older, args.home), args.id)
    if op == "preview":
        return backup.scan(records)
    return backup.restore(Store(args.home), records, args.target, args.expected)
