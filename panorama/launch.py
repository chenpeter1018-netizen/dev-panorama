"""Launch the extracted preview from its own directory with an isolated interpreter."""

import argparse
import importlib.util
import os
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
REQUIRED = (
    "panorama/bridge.py",
    "panorama/edition.py",
    "panorama/updates.py",
    "panorama/backup.py",
    "panorama/storage.py",
    "panorama/web/data.js",
    "panorama/web/data.css",
    "panorama/web/index.html",
    "panorama/web/tour.js",
    "panorama/web/tour.css",
    "panorama/web/app.js",
    "design/D04/icons.js",
    "design/D04/ridge.png",
    "skills/dev-panorama/SKILL.md",
)


def main():
    if sys.version_info < (3, 12):
        print("Python 3.12+ required. See START-HERE.html.")
        return 1
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        import sqlite3

        sys.path.insert(0, str(APP))
        from panorama.enable import PORT
        from panorama.server import serve
        from panorama.store import Problem, Store
    except ImportError as exc:
        print(f"Missing module / 缺少模块 · {exc.name}")
        print("Check Python and extract the entire ZIP. 请检查 Python 并完整解压。")
        return 1

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check prerequisites without opening a server or creating data",
    )
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be in 0..65535")
    missing = [name for name in REQUIRED if not (APP / name).is_file()]
    if missing:
        print("Incomplete download / 请完整解压 · " + ", ".join(missing))
        return 1
    home = APP / ".panorama" / "local"
    print(
        f"Thoth Console D28  |  Python {sys.version.split()[0]}  |  SQLite {sqlite3.sqlite_version}"
    )
    if not shutil.which("git"):
        print("Git not detected. Planning works. Code handoffs need Git.")
        print("未检测到 Git。可先规划，代码交接需要 Git。")
    if importlib.util.find_spec("tkinter") is None:
        print(
            "No Tk folder picker. Use the CLI to enable folders. 缺少 Tk，请用命令行启用目录。"
        )
    if args.check:
        print("Runtime and files OK / 运行环境和入口文件可用")
        return 0
    try:
        os.chdir(APP)
        store = Store(home)
    except (sqlite3.Error, OSError):
        print("Cannot open .panorama/local. Check permissions and keep existing data.")
        print("无法打开 .panorama/local。请核对目录权限，并保留原有数据。")
        return 1
    print("Local data / 本机数据 · .panorama/local    Stop / 停止 · Ctrl+C", flush=True)
    try:
        serve(store, args.port, True)
    except Problem as exc:
        if exc.code != "PORT_UNAVAILABLE":
            print(exc.code)
            return 1
        print(
            f"Port {args.port} unavailable. Retry on a free port / 端口不可用，请改用空闲端口。"
        )
        print(
            "start-D28.cmd --port 0" if os.name == "nt" else "sh start-D28.sh --port 0"
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
