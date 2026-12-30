"""Verify the built Windows ZIP without opening a browser or touching the real desktop."""
import base64
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from panorama.edition import BUILD
from panorama.updates import inspect_bundle

NAME = f"Thoth-Console-{BUILD}-windows-x64"
PORT = 19453


def get(path):
    with_request = HTTPConnection("127.0.0.1", PORT, timeout=5)
    try:
        with_request.request("GET", path)
        response = with_request.getresponse()
        assert response.status == 200
        return response.read()
    finally:
        with_request.close()


def verify(base, app):
    user = base / "独立 user"
    user.mkdir()
    home = user / "Dev Panorama" / "local"
    project = base / "中文 project"
    project.mkdir()
    system = Path(os.environ["SystemRoot"]) / "System32"
    env = dict(os.environ, LOCALAPPDATA=str(user), PYTHONHOME="ignore", PYTHONPATH="ignore",
               PANORAMA_HOME=str(base / "wrong"), PATH=str(system))
    assert subprocess.run([str(system / "where.exe"), "python"], env=env, cwd=base,
                          capture_output=True).returncode != 0
    exe = "Dev Panorama.exe"

    def run(*args, ok=True, cwd=base):
        result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=45)
        assert (result.returncode == 0) == ok, (args, result.returncode, result.stdout, result.stderr)
        return result.stdout.strip()

    @contextmanager
    def live():
        with subprocess.Popen([app / exe, "--control"], cwd=base, env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
            try:
                response = p.stdout.readline()
                assert response.startswith(b"READY 19453 no-git"), response
                yield
            finally:
                p.stdin.close()
                assert p.wait(timeout=35) == 0

    assert run(app / exe, "--check").startswith(b"OK new no-git")
    assert not home.exists()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", PORT))
        sock.listen()
        assert b"PORT_UNAVAILABLE" in run(app / exe, "--control", ok=False)
        assert not home.exists()
    with live():
        assert json.loads(get("/api/projects"))["projects"] == []
        assert json.loads(get("/api/projects"))["desktop"]
        assert b"desktopEdition" in get("/app.js")
        assert run(app / exe, "--control").startswith(b"EXISTING 19453")
        health = json.loads(get("/api/health"))
        assert health["version"] == "D28" and health["build"] == BUILD
        assert run(app / exe, "--check").endswith(b" online")
        cli = app / "panorama.cmd"
        result = json.loads(run(cli, "-p", "studio", "enable", "--root", project,
                                "--no-open", "--no-desktop", "--docs", "off"))
        assert result["project"] == "studio"
        assert json.loads(get("/api/projects"))["projects"][0]["id"] == "studio"
        entry = project / ".panorama/project.cmd"
        assert "project.cmd" in (project / "AGENTS.md").read_text("utf8")
        assert "project.cmd" in (project / ".agents/skills/dev-panorama/SKILL.md").read_text("utf8")
        assert json.loads(run(entry, "resume", cwd=project))["project"] == "studio"
        config = json.loads(run(entry, "connect", "--handoff", "--check", cwd=project))
        assert "panorama_handoff" in config["check"]["tools"]
        assert Path(json.loads(config["json"])["mcpServers"]["panorama"]["command"]) == app / "runtime/python.exe"
        assert not (base / "wrong").exists() and not (app / ".panorama").exists()
    catalog = home / "catalog.sqlite3"
    before = catalog.read_bytes()
    # Exercise the actual Windows swap helper with no GUI or real desktop data.
    fingerprint = inspect_bundle(app, BUILD)
    for failure in (True, False):
        work = Path(tempfile.mkdtemp(dir=base, prefix=".thoth-update-"))
        worker = work / "Update.exe"
        shutil.copyfile(app/exe, worker)
        candidate = work/"next"
        shutil.copytree(app, candidate)
        marker = candidate / "START.txt"
        marker.write_text("replacement", encoding="utf8")
        manifest = candidate / "distribution.json"
        files = json.loads(manifest.read_text("utf8"))
        files["START.txt"] = sha256(marker.read_bytes()).hexdigest()
        if failure:
            # Pass integrity checks but fail the isolated launch check.
            desktop = candidate / "panorama/desktop.py"
            desktop.write_text("raise SystemExit(1)", encoding="utf8")
            files["panorama/desktop.py"] = sha256(desktop.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(files), encoding="utf8")
        with subprocess.Popen([app/exe, "--check"], env=env, cwd=base, stdout=subprocess.PIPE) as proc:
            run(worker, "--test-swap", str(proc.pid), base64.b64encode(app.name.encode()).decode(),
                fingerprint, inspect_bundle(candidate, BUILD), ok=not failure)
            assert proc.wait(timeout=10) == 0
        if failure:
            assert inspect_bundle(app, BUILD) == fingerprint and candidate.exists()
        else:
            assert (app/"START.txt").read_text("utf8") == "replacement"
            assert inspect_bundle(work/"previous", BUILD) == fingerprint
        assert json.loads(run(entry, "resume", cwd=project))["project"] == "studio"
        assert "panorama_handoff" in json.loads(run(entry, "connect", "--handoff", "--check", cwd=project))["check"]["tools"]
        assert catalog.read_bytes() == before
    moved = base / "另一目录 updated"
    app.rename(moved)
    app = moved
    assert run(app / exe, "--check").startswith(b"OK ready no-git")
    assert run(app / exe, "--check").endswith(b" offline")
    with live():
        assert json.loads(get("/api/projects"))["projects"][0]["id"] == "studio"
    assert catalog.read_bytes() == before
    catalog.rename(home / "kept")
    assert b"CATALOG_MISSING" in run(app / exe, "--control", ok=False)
    assert not catalog.exists()
    catalog.write_bytes(b"damaged")
    assert b"CATALOG_INVALID" in run(app / exe, "--control", ok=False)
    assert catalog.read_bytes() == b"damaged"
    (app / "panorama/web/data.js").write_text("mixed release")
    assert b"PACKAGE" in run(app / exe, "--check", ok=False)


if __name__ == "__main__":
    archive = ROOT / ".panorama" / (NAME + ".zip")
    assert sha256(archive.read_bytes()).hexdigest() == archive.with_suffix(".zip.sha256").read_text().split()[0]
    with tempfile.TemporaryDirectory(prefix="D28 本机 ") as tmp, ZipFile(archive) as z:
        assert z.testzip() is None
        z.extractall(tmp)
        verify(Path(tmp), Path(tmp) / NAME)
        print("PASS Windows desktop, empty PATH for Python/Git, Unicode, CLI and MCP, "
              "reuse, port conflict, shutdown, relocation, catalog and package recovery checks")

