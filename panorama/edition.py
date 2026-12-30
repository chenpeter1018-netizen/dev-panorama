"""Identify the Windows bundle by its own interpreter, never a client-supplied flag."""
import os
import base64
from pathlib import Path
import subprocess
import sys

from .workspace import Problem, require

APP = Path(__file__).resolve().parents[1]
BUILD = "D28.3"
DESKTOP = os.name == "nt" and Path(sys.executable).resolve().parent == APP / "runtime"
PORT = 19453 if DESKTOP else 19452


def default_home():
    if not DESKTOP:
        return os.getenv("PANORAMA_HOME") or ".panorama/local"
    base = Path(os.environ.get("LOCALAPPDATA", ""))
    require(base.is_absolute() and base.is_dir(), "DATA_PATH")
    home = base.resolve() / "Dev Panorama" / "local"
    require(home.resolve() == home, "DATA_PATH")
    return str(home)


def wrapper_command():
    return r".\.panorama\project.cmd" if DESKTOP else "python -B .panorama/project.py"


def picker(kind):
    """Use the native desktop dialog on an STA thread. No path from an HTTP body."""
    require(DESKTOP and kind in ("open", "save", "older", "folder"), "BAD_COMMAND")
    try:
        result = subprocess.run(
            [APP / "Dev Panorama.exe", "--pick", kind],
            timeout=180, capture_output=True, check=False,
        )
        require(result.returncode == 0, "PICKER_UNAVAILABLE")
        path = base64.b64decode(result.stdout.strip(), validate=True).decode("utf8")
        require(path, "CANCELLED")
        require(Path(path).is_absolute(), "PICKER_UNAVAILABLE")
        return path
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise Problem("PICKER_UNAVAILABLE") from exc
