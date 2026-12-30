"""Windows desktop process. The controller owns a pipe for orderly shutdown."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from threading import Thread
from contextlib import closing

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from panorama.edition import APP, DESKTOP, PORT, default_home
from panorama.workspace import Problem, require


def inspect_data(home):
    """Never initialize a replacement catalog alongside orphaned records."""
    for path in (home.parent, home, home / "catalog.sqlite3"):
        require(not path.is_symlink() and not path.is_junction(), "DATA_PATH")
    if not home.exists():
        return "new"
    require(home.is_dir(), "DATA_PATH")
    catalog = home / "catalog.sqlite3"
    if not catalog.exists():
        require(not any(home.iterdir()), "CATALOG_MISSING")
        return "new"
    require(catalog.is_file() and catalog.stat().st_size > 0 and catalog.stat().st_nlink == 1,
            "CATALOG_INVALID")
    from panorama.store import slug
    try:
        with closing(sqlite3.connect(catalog.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            require(db.execute("PRAGMA quick_check").fetchone()[0] == "ok", "CATALOG_INVALID")
            for row in db.execute("SELECT id,name,vision,root,created FROM projects"):
                path = home / ("project-" + slug(row[0]) + ".sqlite3")
                require(path.is_file() and not path.is_symlink() and path.stat().st_size > 0
                        and path.stat().st_nlink == 1, "PROJECT_MISSING")
        return "ready"
    except sqlite3.Error as exc:
        raise Problem("CATALOG_INVALID") from exc


def verify_files(folder):
    """Detect incomplete extraction or mixed files before opening a writable store."""
    try:
        expected = json.loads((folder / "distribution.json").read_text("utf8"))
        require(isinstance(expected,dict) and {"panorama/server.py", "runtime/python.exe", "panorama/web/app.js"} <= set(expected),
                "PACKAGE")
        for name, signature in expected.items():
            require(not Path(name).anchor and ".." not in Path(name).parts, "PACKAGE")
            path = folder / name
            require(path.resolve() == path and path.is_relative_to(folder)
                    and path.is_file() and not path.is_symlink(), "PACKAGE")
            with path.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == signature, "PACKAGE")
    except (ValueError, TypeError, AttributeError, OSError) as exc:
        raise Problem("PACKAGE") from exc


def dispatch(action):
    require(DESKTOP and action in ("check", "start", "shortcut"), "PACKAGE")
    verify_files(APP)
    from panorama.server import Server
    from panorama.enable import running
    from panorama.store import Store

    home = Path(default_home())
    state = inspect_data(home)
    if action == "shortcut":
        from panorama.enable import desktop_shortcut
        print(desktop_shortcut(Store(home, readonly=True), None, PORT), flush=True)
        return
    git = "git" if shutil.which("git") else "no-git"
    if action == "check":
        service = "offline"
        if state == "ready":
            try:
                if running(Store(home, readonly=True), PORT):
                    service = "online"
            except Problem:
                service = "mismatch"
        print("OK", state, git, sys.version.split()[0], sqlite3.sqlite_version, service, flush=True)
        return
    # A live same-edition, same-workspace instance may already own the port.
    if state == "ready" and running(Store(home, readonly=True), PORT):
        print("EXISTING", PORT, git, flush=True)
        return
    try:
        # Bind before creating the catalog. Fail closed on foreign listeners.
        server = Server(None, PORT)
    except OSError as exc:
        raise Problem("PORT_UNAVAILABLE") from exc
    with server:
        server.attach_store(Store(home))
        server.updates.on_exit = lambda: print("UPDATE", flush=True)
        server.daemon_threads = False

        def supervise():
            try:
                sys.stdin.buffer.readline()
            finally:
                server.shutdown()

        Thread(target=supervise, daemon=True).start()
        print("READY", PORT, git, flush=True)
        server.serve_forever(poll_interval=0.15)


if __name__ == "__main__":
    try:
        dispatch(sys.argv[1])
    except Problem as exc:
        print("ERROR", exc.code, flush=True)
        sys.exit(1)
    except (OSError, sqlite3.Error):
        print("ERROR DATA_PATH", flush=True)
        sys.exit(1)

