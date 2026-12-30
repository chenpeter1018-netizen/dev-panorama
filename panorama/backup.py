"""Portable project records. Only the local schema can create tables or triggers."""

import base64
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path

from . import drafts, knowledge, versions, records
from .store import (
    LOCAL,
    SCHEMA,
    Problem,
    Store,
    field,
    now,
    pack,
    require,
    resource,
    revision,
    slug,
    uid,
)

FORMAT = "dev-panorama.project.v1"
MAX_TOTAL = 768 * 1024 * 1024
MAX_LINE = 32 * 1024 * 1024
# User supplied column names, SQL, indexes and triggers are never accepted.
COLUMNS = {
    "local_records": "id,version,kind,created,body",
    "sessions": "id,platform,agent,model,ref,registered",
    "ideas": "id,title,task",
    "tasks": "id,title,status,position,scope,grant_to,baseline,run,checkpoint",
    "runs": "id,task,session,previous,started,ended",
    "checkpoints": "id,task,run,note,checks,next,snapshot,created,actor",
    "resources": "id,name,kind,env,location",
    "events": "rev,op,actor,task,run,note,created,request,fingerprint,result",
    "plan": "id,body",
    "manifests": "scope,summary,files",
    "milestones": "seq,name,title,checks,created,recorder,rev,snapshot",
    "knowledge": "id,path,format,bytes,fingerprint,coverage,created,task,resource,source,version,body,plain",
    "planner_drafts": "mode,title,created,base,body",
}
EXTRA = {
    "local_records": records.SCHEMA,
    "plan": "CREATE TABLE plan(id INTEGER PRIMARY KEY,body TEXT NOT NULL)",
    "manifests": "CREATE TABLE manifests(scope TEXT,summary TEXT,files TEXT NOT NULL,PRIMARY KEY(scope,summary))",
    "milestones": versions.SCHEMA,
    "knowledge": knowledge.SCHEMA,
}
INVALID = "BACKUP_INVALID"


def regular(path):
    require(
        path.is_file()
        and not path.is_symlink()
        and not path.is_junction()
        and path.stat().st_nlink == 1,
        "UNSAFE_PATH",
    )


def exists(db, table):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
    )


@contextmanager
def reader(path):
    regular(path)
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    ) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        yield db


def project_records(store, pid):
    """Hold both SQLite snapshots through the stream, including drafts outside the task revision."""
    with ExitStack() as stack:
        catalog = stack.enter_context(reader(store.catalog))
        meta = None
        if pid is not None:
            pid = slug(pid)
            entry = catalog.execute(
                "SELECT id,name,vision,created FROM projects WHERE id=?", (pid,)
            ).fetchone()
            require(entry, "NOT_FOUND")
            meta = dict(entry)
            db = stack.enter_context(reader(store.path(pid)))
            require(db.execute("PRAGMA quick_check").fetchone()[0] == "ok", INVALID)
        yield ["header", {"format": FORMAT, "project": meta}]
        if meta:
            for name, columns in COLUMNS.items():
                if name == "planner_drafts" or (name in EXTRA and not exists(db, name)):
                    continue
                for row in db.execute(f"SELECT {columns} FROM {name} ORDER BY rowid"):
                    values = dict(row)
                    if name == "knowledge":
                        values["body"] = base64.b64encode(values["body"]).decode(
                            "ascii"
                        )
                    yield [name, values]
        if exists(catalog, "planner_drafts"):
            for row in catalog.execute(
                "SELECT "
                + COLUMNS["planner_drafts"]
                + " FROM planner_drafts WHERE owner=? ORDER BY rowid",
                (pid or "",),
            ):
                yield ["planner_drafts", dict(row)]


def file_records(path):
    """Line limits are checked before decoding. No archives are extracted."""
    regular(path)
    require(path.stat().st_size <= MAX_TOTAL, "BACKUP_LIMIT")
    checksum = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            line = f.readline(MAX_LINE + 1)
            require(line and len(line) <= MAX_LINE, INVALID)
            item = json.loads(line.decode("utf8"))
            require(
                type(item) is list and len(item) == 2 and isinstance(item[0], str),
                INVALID,
            )
            if item[0] == "end":
                require(item[1] == checksum.hexdigest() and not f.read(1), INVALID)
                return
            checksum.update(line)
            yield item


@contextmanager
def valid_input():
    try:
        yield
    except (
        TypeError,
        ValueError,
        IndexError,
        KeyError,
        AttributeError,
        RecursionError,
        OverflowError,
        sqlite3.DatabaseError,
    ) as exc:
        raise Problem(INVALID) from exc


def check_record(name, row):
    require(
        name in COLUMNS
        and isinstance(row, dict)
        and set(row) == set(COLUMNS[name].split(",")),
        INVALID,
    )
    require(all(x is None or type(x) in (int, str) for x in row.values()), INVALID)
    if name in ("ideas", "resources", "runs", "checkpoints", "knowledge"):
        prefix = {"ideas":"I","resources":"L","runs":"R","checkpoints":"C","knowledge":"K"}[name]
        require(re.fullmatch(prefix + r"-[a-f0-9]{12}", row["id"]), INVALID)
    for key in ("run","task","session","actor","resource","checkpoint","previous","grant_to"):
        if row.get(key):
            require(re.fullmatch(r"(?:[A-Za-z0-9_-]{1,64}|@web|@local)", row[key]), INVALID)
    if name == "local_records":
        records.check_record(row)
    elif name == "events":
        require(re.fullmatch(r"[a-z_.]+", row["op"]), INVALID)
        if row["result"]:
            require(isinstance(json.loads(row["result"]), dict), INVALID)
        require(type(row["rev"]) is int, INVALID)
    elif name == "knowledge":
        raw = base64.b64decode(row["body"], validate=True)
        require(
            0 < len(raw) <= knowledge.MAX_FILE
            and len(raw) == row["bytes"]
            and hashlib.sha256(raw).hexdigest() == row["fingerprint"]
            and row["format"] in knowledge.FORMATS,
            INVALID,
        )
    elif name == "resources":
        resource(row)
    elif name == "tasks":
        require(
            row["status"] in ("queued", "running", "interrupted", "review", "accepted")
            and re.fullmatch(r"T-\d{3,}", row["id"]),
            INVALID,
        )
    elif name == "sessions":
        require(re.fullmatch(r"S-[a-f0-9]{12}", row["id"]), INVALID)
    elif name in ("planner_drafts", "plan"):
        require(isinstance(json.loads(row["body"])["spec"], dict), INVALID)
        if name == "planner_drafts":
            require(row["mode"] in ("new", "active"), INVALID)
    elif name == "milestones":
        require(json.loads(row["snapshot"])["schema"] == 1, INVALID)


def scan(records, *, output=None, insert=None):
    """One digest covers every exported row, including records with no event revision."""
    counts = dict.fromkeys(COLUMNS, 0)
    counts.update(running=0, grants=0, bytes=0)
    total = 0
    checksum = hashlib.sha256()
    project = None
    rev = 0
    with valid_input(), closing(records):
        for name, row in records:
            if not total:
                require(
                    name == "header"
                    and type(row) is dict
                    and set(row) == {"format", "project"}
                    and row["format"] == FORMAT,
                    INVALID,
                )
                project = row["project"]
                if project is not None:
                    require(
                        type(project) is dict
                        and set(project) == {"id", "name", "vision", "created"},
                        INVALID,
                    )
                    slug(project["id"])
                    field(project, "name", 80)
                    field(project, "vision", 300, False)
                    require(isinstance(project["created"], str), INVALID)
            else:
                require(project is not None or name == "planner_drafts", INVALID)
                check_record(name, row)
                counts[name] += 1
                if name == "events":
                    require(row["rev"] > rev, INVALID)
                    rev = row["rev"]
                elif name == "tasks":
                    counts["running"] += int(row["status"] == "running")
                    counts["grants"] += int(bool(row["grant_to"]))
                elif name == "knowledge":
                    counts["bytes"] += row["bytes"]
                    require(
                        counts["bytes"] <= 256 * 1024 * 1024 and counts[name] <= 1000,
                        "BACKUP_LIMIT",
                    )
            line = (pack([name, row]) + "\n").encode()
            total += len(line)
            require(len(line) <= MAX_LINE and total + 100 <= MAX_TOTAL, "BACKUP_LIMIT")
            checksum.update(line)
            if output:
                output.write(line)
            if insert:
                insert(name, row)
        require(
            total and (rev if project else counts["planner_drafts"]), "BACKUP_EMPTY"
        )
        fingerprint = checksum.hexdigest()
        if output:
            output.write((pack(["end", fingerprint]) + "\n").encode())
        return {
            "project": project,
            "counts": counts,
            "rev": rev,
            "fingerprint": fingerprint,
        }


def export(store, pid, destination):
    """Publish only a complete verified file, with no overwrite."""
    target = Path(destination).absolute()
    require(
        target.suffix.lower() == ".dpbackup"
        and not target.is_symlink()
        and not target.exists()
        and target.parent.is_dir()
        and target.parent.resolve() == target.parent,
        "BACKUP_DESTINATION",
    )
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder) / "data"
        with temp.open("xb") as out:
            info = scan(project_records(store, pid), output=out)
        require(scan(file_records(temp)) == info, INVALID)
        publish_file(temp, target)
    return {**info, "file": str(target)}


def publish_file(source, target):
    # An exclusive create also works on filesystems without hard links.
    fd = os.open(
        target, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600
    )
    try:
        with os.fdopen(fd, "wb") as out, source.open("rb") as src:
            shutil.copyfileobj(src, out)
            out.flush()
            os.fsync(out.fileno())
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def align_spec(body, pid):
    data = json.loads(body)
    data["spec"]["id"] = pid
    return pack(data)


def stage_rows(db, pid):
    seen = set()

    def insert(name, row):
        if name == "header":
            require((pid is None) == (row["project"] is None), "BAD_COMMAND")
            return
        if name in EXTRA and name not in seen:
            db.execute(EXTRA[name])
            seen.add(name)
        if name == "sessions":
            row["credential"] = "archived:" + row["id"]
        if name == "plan":
            row["body"] = align_spec(row["body"], pid)
        if name == "knowledge":
            row["body"] = base64.b64decode(row["body"], validate=True)
        if name == "planner_drafts":
            row.update(id=uid("D-"), owner=pid or "")
            if row["mode"] == "active":
                require(pid, INVALID)
                row["body"] = align_spec(row["body"], pid)
        # Column names come from the local allowlist, never from the file.
        columns = COLUMNS[name]
        if name == "sessions":
            columns += ",credential"
        if name == "planner_drafts":
            columns += ",id,owner"
        params = [row[col] for col in columns.split(",")]
        db.execute(
            f"INSERT INTO {name}({columns}) VALUES ({','.join('?' for _ in params)})",
            params,
        )

    return insert


def detach(db, stamp):
    """Keep workers for attribution only. No authority survives a new copy."""
    for task in db.execute(
        "SELECT id,run,status,grant_to FROM tasks WHERE status='running' OR grant_to IS NOT NULL"
    ).fetchall():
        tid, run, status, grant = task
        if status == "running":
            require(
                db.execute(
                    "UPDATE runs SET ended=? WHERE id=? AND task=? AND ended IS NULL",
                    (stamp, run, tid),
                ).rowcount
                == 1,
                INVALID,
            )
            db.execute(
                "UPDATE tasks SET status='interrupted',checkpoint=NULL WHERE id=?",
                (tid,),
            )
            op = "task.hold"
        else:
            require(grant and status in ("queued", "interrupted"), INVALID)
            op = "task.revoke"
        db.execute("UPDATE tasks SET grant_to=NULL,baseline=NULL WHERE id=?", (tid,))
        db.execute(
            "INSERT INTO events(op,actor,task,run,note,created) VALUES(?,?,?,?,?,?)",
            (
                op,
                LOCAL,
                tid,
                run,
                "Paused on restore" if op == "task.hold" else grant,
                stamp,
            ),
        )
    db.execute(
        "INSERT INTO events(op,actor,note,created) VALUES('project.restore',?,?,?)",
        (LOCAL, "Detached copy", stamp),
    )


def restore(store, records, pid, expected):
    """Stage and validate before registering a fresh, unbound copy. Never replace a project."""
    require(not store.readonly, "READ_ONLY")
    require(
        isinstance(expected, str) and re.fullmatch("[0-9a-f]{64}", expected),
        "BACKUP_REVIEW",
    )
    if pid is not None:
        slug(pid)
    with tempfile.TemporaryDirectory(dir=store.home) as directory:
        staging = Store(directory)
        path = staging.path(pid or "drafts")
        with closing(staging.connect(path)) as db:
            db.executescript(SCHEMA)
            db.execute(drafts.SCHEMA)
            db.execute("BEGIN")
            info = scan(records, insert=stage_rows(db, pid))
            require(info["fingerprint"] == expected, "BACKUP_CHANGED")
            project = info["project"]
            if project:
                require(
                    db.execute("SELECT op FROM events ORDER BY rev LIMIT 1").fetchone()[
                        0
                    ]
                    == "project.create",
                    INVALID,
                )
                detach(db, now())
                info["new_rev"] = revision(db)
            db.commit()
            require(db.execute("PRAGMA quick_check").fetchone()[0] == "ok", INVALID)
            pending = db.execute(
                "SELECT * FROM planner_drafts ORDER BY rowid"
            ).fetchall()
            db.execute("DROP TABLE planner_drafts")
        if project:
            with closing(staging.connect(staging.catalog)) as catalog:
                catalog.execute(
                    "INSERT INTO projects VALUES(?,?,?,NULL,?)",
                    (pid, project["name"], project["vision"], project["created"]),
                )
            with valid_input():
                staging.state(pid)
        with closing(store.connect(store.catalog)) as catalog:
            catalog.execute("BEGIN IMMEDIATE")
            if pending:
                catalog.execute(drafts.SCHEMA)
                catalog.executemany(
                    "INSERT INTO planner_drafts VALUES(?,?,?,?,?,?,?)", pending
                )
            if project:
                target = store.path(pid)
                require(
                    not catalog.execute(
                        "SELECT 1 FROM projects WHERE id=?", (pid,)
                    ).fetchone()
                    and not os.path.lexists(target)
                    and not os.path.lexists(store.home / "profiles" / pid)
                    and not any(
                        os.path.lexists(str(target) + s)
                        for s in ("-wal", "-shm", "-journal")
                    ),
                    "ID_TAKEN",
                )
                catalog.execute(
                    "INSERT INTO projects VALUES(?,?,?,NULL,?)",
                    (pid, project["name"], project["vision"], project["created"]),
                )
                publish_file(path, target)
                try:
                    catalog.commit()
                except BaseException:
                    target.unlink(missing_ok=True)
                    raise
            else:
                catalog.commit()
        return {"project": pid, "drafts": len(pending), "rev": info.get("new_rev")}
