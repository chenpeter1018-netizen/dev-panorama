"""Redacted export, stage accounting and read-only report contracts."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from test_d22 import RelayFixture

from panorama.relay_report import build, example_case, generate, markdown, preview
from panorama.store import Store


class ReportTests(RelayFixture):
    def cli(self, *args, success=True):
        cmd = [sys.executable, "-B", "-m", "panorama", "--home", str(self.home), *args]
        result = subprocess.run(
            cmd,
            cwd=Path(__file__).resolve().parents[1],
            check=False,
            capture_output=True,
            env={**os.environ, "TMPDIR": str(self.home.parent)},
        )
        self.assertEqual(result.returncode, 0 if success else 2, result.stdout)
        return result.stdout.decode().replace("\r\n", "\n").rstrip()

    def test_examples_need_no_projects_store_or_clients(self):
        with patch("panorama.relay_report.report", side_effect=AssertionError):
            for kind in ("complete", "gap"):
                for lang in ("zh", "en"):
                    response = preview(None, {"lang": lang, "example": kind})
                    d = response["report"]
                    self.assertEqual(d["source"], "example")
                    self.assertEqual(d["example"], kind)
                    self.assertIn(d["origin"], response["markdown"])
                    self.assertEqual(d["metrics"]["automatic"], 1)
                    self.assertEqual(
                        d["metrics"]["explicit"], 2 if kind == "complete" else 1
                    )
                    self.assertEqual(
                        d["phase"], "review" if kind == "complete" else "blocked"
                    )
        self.assertFalse((self.home / "relay.sqlite3").exists())

    def test_no_fallback_to_private_case_or_project(self):
        for body in (
            {"lang": "zh"},
            {"example": None, "lang": "en"},
            {"id": None, "lang": "zh"},
            {"id": "anything", "example": "gap", "lang": "zh"},
            {"example": "complete", "lang": "en", "note": "private"},
            {"example": "bad", "lang": "en"},
            {"example": "gap", "lang": "other"},
        ):
            self.denied("BAD_COMMAND", preview, self.store, body)
        self.denied("NOT_FOUND", generate, self.store, "zh")
        self.assertIn(
            "BAD_COMMAND",
            self.cli("-p", "test", "relay-report", "--example", "gap", success=False),
        )
        self.assertIn(
            "BAD_COMMAND", self.cli("-s", "profile", "relay-report", success=False)
        )

    def test_redaction_is_positive_selection_in_both_formats(self):
        secret = "REDACTION_SENTINEL"
        c = example_case(False)
        c.update(
            folder=secret,
            stamp=secret,
            id=secret,
            marker=secret,
            secret=secret,
            rev=secret,
            reason=secret,
        )
        c["stages"][0].update(
            reported=secret,
            client=secret,
            summary=secret,
            session=secret,
            run=secret,
            checkpoint=secret,
            note=secret,
            claim=secret,
            grant_rev=secret,
        )
        c["stages"][0]["checks"][secret] = True
        c["files"][secret] = True
        for lang in ("zh", "en"):
            doc = build(c, lang)
            self.assertNotIn(secret, json.dumps(doc) + markdown(doc))
            self.assertEqual(doc["phase"], "blocked")
            self.assertIsNone(doc["stages"][0]["reported"])
            self.assertEqual(doc["metrics"]["verified"], 0)

    def test_unavailable_is_unknown_not_success(self):
        self.create()
        self.folder.rename(self.folder.with_name("missing"))
        doc = generate(self.store, "zh", key=self.key)
        self.assertEqual(doc["phase"], "unavailable")
        self.assertEqual(set(doc["metrics"].values()), {None})
        self.assertEqual(set(doc["workspace"].values()), {"unknown"})
        self.assertNotIn("已核对步骤 0/3", markdown(doc))
        self.assertFalse(self.folder.exists())

    def test_phase_and_file_changes_override_historical_success(self):
        self.create()
        for i in range(3):
            self.run_step(i)
        doc = generate(self.store, "en")
        self.assertEqual(doc["metrics"]["handoffs"], 2)
        self.assertEqual(doc["metrics"]["automatic"], 3)
        self.assertEqual(doc["metrics"]["logged"], 3)
        self.assertEqual(doc["phase"], "review")
        (self.src / "draft.txt").write_text("sensitive editable input", "utf8")
        after = generate(self.store, "en")
        self.assertEqual(after["metrics"]["verified"], 3)
        self.assertEqual(after["phase"], "blocked")
        self.assertEqual(after["workspace"]["draft.txt"], "missing")
        self.assertNotIn("sensitive editable input", markdown(after))

    def test_real_logs_and_transfers_can_disagree(self):
        self.create()
        self.run_step()
        self.run_step(1, marker=False)
        doc = generate(self.store, "zh")
        self.assertEqual(doc["phase"], "blocked")
        self.assertEqual(doc["reason"], "marker")
        self.assertEqual(doc["metrics"]["logged"], 2)
        self.assertEqual(doc["metrics"]["claims_across_platforms"], 1)
        self.assertEqual(doc["metrics"]["handoffs"], 0)
        self.assertEqual(doc["stages"][1]["checks"]["marker"], "missing")
        self.assertEqual(doc["workspace"]["en.txt"], "ok")
        self.assertEqual(set(doc["stages"][2]["checks"].values()), {"waiting"})

    def test_active_case_pending_issues_and_clean_manual_log(self):
        self.create()
        token = "fixture-secret" * 5
        sid = self.register_host(token, "Codex CLI")
        self.command(token, "work.begin", note="turn")
        grant = self.access(self.current(), sid)

        def brief():
            return self.lab.preflight(self.key, "T-001", token, brief=True)

        run = self.command(token, "run.claim", **brief()["claim_data"])["run"]
        working = generate(self.store, "zh")
        self.assertEqual(working["phase"], "working")
        self.assertEqual(working["metrics"]["pending_logs"], 1)
        self.assertEqual(working["metrics"]["closed"], 0)
        self.assertEqual(working["stages"][0]["checks"]["marker"], "waiting")
        self.assertEqual(working["workspace"]["zh.txt"], "waiting")
        self.command(token, "context.ack", rules="AGENTS.md", **brief()["ack_data"])
        (self.src / "zh.txt").write_bytes("立即预约".encode())
        note = "PRIVATE-CONVERSATION " + grant["marker"]
        self.command(token, "turn.record", task="T-001", run=run, note=note)
        self.command(
            token,
            "run.interrupt",
            task="T-001",
            run=run,
            note=note,
            checks="private",
            next="new",
        )
        before = self.lab.state(self.key)
        response = preview(
            Store(self.home, readonly=True), {"id": self.key, "lang": "en"}
        )
        doc = response["report"]
        self.assertEqual(doc["metrics"]["explicit"], 1)
        self.assertEqual(doc["metrics"]["reminders"], 0)
        self.assertEqual(doc["source"], "local")
        self.assertEqual(doc["stages"][0]["reported"], "Codex")
        self.assertEqual(doc["stages"][0]["state"], "verified")
        self.assertEqual(doc["stages"][0]["events"]["end"], doc["revision"])
        raw = json.dumps(response, ensure_ascii=False)
        for value in (
            str(self.home.parent),
            sid,
            run,
            self.key,
            token,
            "PRIVATE-CONVERSATION",
            grant["marker"],
            self.current()["stamp"],
            self.current()["stages"][0]["checkpoint"],
        ):
            self.assertNotIn(value, raw)
        self.assertEqual(
            json.loads(
                self.cli(
                    "relay-report",
                    "--case",
                    self.key,
                    "--lang",
                    "en",
                    "--format",
                    "json",
                )
            ),
            doc,
        )
        self.assertEqual(self.cli("relay-report", "--lang", "en"), response["markdown"])
        self.assertEqual(self.lab.state(self.key), before)

    def owner_event(self, op):
        self.lab.apply(
            self.key,
            {
                "op": op,
                "request": "owner-" + op,
                "expected_rev": self.current()["rev"],
                "data": {"task": "T-001", "note": "Owner review"},
            },
            web=True,
        )

    def test_wrong_marker_suffix_is_incomplete(self):
        self.create()
        self.run_step(suffix="a")
        self.assertEqual(generate(self.store, "en")["reason"], "first_marker")

    def test_running_second_stage_does_not_mask_first_stage_changes_or_hold(self):
        self.create()
        self.run_step()
        token = "a" * 50
        sid = self.register_host(token, "dsh")
        self.access(self.current(), sid)
        b = self.lab.preflight(self.key, "T-001", token, brief=True)
        self.command(token, "run.claim", **b["claim_data"])
        self.assertEqual(generate(self.store, "zh")["workspace"]["en.txt"], "waiting")
        (self.src / "zh.txt").write_bytes("立即预约".encode())
        blocked = generate(self.store, "zh")
        self.assertEqual(blocked["phase"], "blocked")
        self.assertEqual(blocked["workspace"]["zh.txt"], "missing")
        (self.src / "zh.txt").write_bytes("立即预约\n".encode())
        self.owner_event("task.hold")
        held = generate(self.store, "zh")
        self.assertEqual(held["phase"], "blocked")
        self.assertEqual(held["reason"], "hold")
        self.assertEqual(held["metrics"]["closed"], 2)
        self.assertEqual(held["metrics"]["logged"], 1)

    def test_return_does_not_open_a_fourth_stage(self):
        self.create()
        for i in range(3):
            self.run_step(i)
        self.owner_event("task.return")
        sid = self.register_host("a" * 50, "Codex")
        doc = generate(self.store, "en")
        self.assertEqual(doc["phase"], "blocked")
        self.assertEqual(doc["reason"], "chain")
        self.denied("BAD_STATE", self.access, self.current(), sid)
