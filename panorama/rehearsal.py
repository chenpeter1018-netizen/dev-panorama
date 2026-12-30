"""Isolated two-session transport check. No model, user workspace or client settings."""

import json
import secrets
import subprocess
import tempfile
import threading
from pathlib import Path

from .connect import configuration
from .mcp import SUPPORTED
from .receipts import receipts
from .store import Problem, Store, pack, require
from .workspace import git

_lock = threading.Lock()


def rpc(command, name, **arguments):
    messages = [
        {
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": SUPPORTED[0],
                "capabilities": {},
                "clientInfo": {"name": "isolated-rehearsal", "version": "D28"},
            },
        },
        {"method": "notifications/initialized"},
        {
            "id": 2,
            "method": "tools/call",
            "params": {"name": "panorama_" + name, "arguments": arguments},
        },
    ]
    payload = "".join(pack(dict(jsonrpc="2.0", **msg)) + "\n" for msg in messages)
    process = subprocess.run(
        [command["command"], *command["args"]],
        input=payload.encode(),
        check=True,
        capture_output=True,
        timeout=8,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    hello, answer = [json.loads(line) for line in process.stdout.splitlines()]
    require(
        hello["result"]["serverInfo"]["name"] == "dev-panorama" and answer["id"] == 2,
        "CHECK_FAILED",
    )
    require(not answer["result"]["isError"], "CHECK_FAILED")
    return answer["result"]["structuredContent"]


def exercise(folder):
    repo = folder / "sample"
    repo.mkdir()
    git(repo, "init", "--quiet", "--template=")
    git(
        repo,
        "-c",
        "core.hooksPath=.git/no-hooks",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=sample@example.invalid",
        "commit",
        "--allow-empty",
        "-qm",
        "isolated test",
    )
    (repo / "src").mkdir()
    (repo / "src" / "sample.txt").write_text("hello", encoding="utf8")
    (repo / "AGENTS.md").write_text("Read the sample label only.", encoding="utf8")
    store = Store(folder / "local")
    pid = "sample"
    store.create({"id": pid, "name": "Rehearsal"}, repo)
    profiles = store.home / "profiles" / pid
    profiles.mkdir(parents=True)

    def issue(op, token="", **data):
        return store.apply(
            pid,
            {
                "op": op,
                "data": data,
                "request": secrets.token_hex(8),
                "expected_rev": store.state(pid)["rev"],
            },
            token=token,
            web=not token,
        )

    task = issue("task.queue", title="Check a sample label")["task"]
    marker = "sample-" + secrets.token_hex(8)
    previous = point = None
    for profile in ("alpha", "beta"):
        token = secrets.token_hex(32)
        (profiles / f"session-{profile}.key").write_text(token, encoding="ascii")
        actor = issue(
            "session.register", token, platform="Test " + profile, agent="Fixture"
        )["session"]
        issue(
            "task.grant",
            task=task,
            session=actor,
            scope="src",
            previous=previous,
            checkpoint=point,
        )
        cfg = configuration(store, pid, task, profile, True)
        command = json.loads(cfg["json"])["mcpServers"]["panorama"]
        before = rpc(command, "brief")
        require(
            before["can_claim"] and before["session"]["id"] == actor, "CHECK_FAILED"
        )
        if previous:
            cp = before["checkpoint"]
            require(
                cp["note"] == marker and cp["id"] == point and cp["run"] == previous,
                "CHECK_FAILED",
            )
        claim = rpc(command, "claim", **before["claim_data"], request="claim")
        brief = rpc(command, "brief")
        require(
            brief["current_holder"] and brief["run"] == claim["run"], "CHECK_FAILED"
        )
        require(
            (repo / "AGENTS.md").read_text("utf8") == "Read the sample label only.",
            "CHECK_FAILED",
        )
        ack = rpc(command, "ack", **brief["ack_data"], request="ack", rules="AGENTS.md")
        require(ack["anchor"] == claim["rev"], "CHECK_FAILED")
        receipt = rpc(
            command,
            "submit" if previous else "interrupt",
            rev=ack["rev"],
            run=claim["run"],
            request="save",
            note=marker,
            checks="Sample only",
            next="Check the label",
        )
        previous, point = claim["run"], receipt["checkpoint"]
    data = receipts(store, pid, task)
    runs = data["tasks"][0]["runs"]
    require(
        data["counts"]["transfers"] == 1
        and len(runs) == 2
        and not data["issues"]
        and data["tasks"][0]["status"] == "review"
        and all(r["ack"] and r["summary"] for r in runs),
        "CHECK_FAILED",
    )
    return {
        "mode": "isolated",
        "models": False,
        "status": "review",
        "matched": True,
        "stages": [
            {
                "claim": r["claim_rev"],
                "ack": r["ack"]["rev"],
                "summary": r["summary"]["rev"],
                "end": r["events"][-1],
            }
            for r in runs
        ],
    }


def rehearsal():
    require(_lock.acquire(blocking=False), "CHECK_BUSY")
    try:
        with tempfile.TemporaryDirectory(prefix="panorama-check-") as tmp:
            return exercise(Path(tmp))
    except (
        OSError,
        subprocess.SubprocessError,
        KeyError,
        ValueError,
        TypeError,
    ) as exc:
        raise Problem("CHECK_FAILED") from exc
    finally:
        _lock.release()
