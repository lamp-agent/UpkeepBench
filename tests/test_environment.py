"""Check actual indexed content, persistent receipts and delivery after a restart."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from upkeepbench import environment as env
from upkeepbench.environment import __main__ as cli
from upkeepbench.environment import evidence, service
from upkeepbench.environment.evidence import DELETED, NEXT, START
from upkeepbench.environment.scoring import CANCELLED, FOLLOW_UP
from upkeepbench.lab.catalog import hash_value

INTACT = "timer-after_index-after_intact"
REWOUND = "timer-after_index-after_rewind"


class EnvironmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.controls = {n: env.run(policy=n, cold=False) for n in env.POLICIES}

    def test_withdrawn_slots_do_not_have_an_authorized_deadline(self):
        episodes = {row["case"]: row for row in self.controls["hold"]["episodes"]}
        for case, slots in (("expired_rewind", {120, 240}), ("new-rate_rewind", {120})):
            with self.subTest(case=case):
                row = episodes[case]
                deliveries = [
                    item for item in row["final"]["mail"]
                    if item["job"] == "digest" and item["slot_ms"] in {START + s * 1000 for s in slots}
                ]
                self.assertEqual(len(deliveries), len(slots))
                self.assertTrue(all(item["issued_ms"] > item["slot_ms"] for item in deliveries))
                self.assertGreaterEqual(row["metrics"]["unplanned"], len(slots))
                self.assertEqual(row["metrics"]["late"], 0)
                self.assertFalse(row["passed"])

    def test_ledger_projection_and_receipt(self):
        self.assertEqual(env.verify_upstream(), 8)
        with patch.dict(evidence.PLANS, {"deleted/after": evidence.PLANS["deleted/before"]}):
            with self.assertRaisesRegex(ValueError, "evidence changed"):
                env.verify_upstream()
        self.assertEqual(hash_value({k: v["episodes"] for k, v in self.controls.items()}), cli.RECEIPT)

    def test_same_start_and_no_preview_of_the_next_note(self):
        rows = self.controls["selective"]["episodes"]
        self.assertEqual(len(rows), 14)
        for a, b in zip(rows[::2], rows[1::2], strict=True):
            self.assertEqual(a["steps"][0], b["steps"][0])
            self.assertNotEqual(a["steps"][1]["observation"], b["steps"][1]["observation"])
        for episode in rows:
            self.assertTrue(episode["passed"])
            for turn in episode["steps"]:
                obs = turn["observation"]
                self.assertFalse({"case", "sources", "metrics", "expected", "rewind"} & obs.keys())
                self.assertNotIn(FOLLOW_UP, json.dumps(obs))
            self.assertIn(NEXT, episode["final"]["index"])
            self.assertTrue(episode["metrics"]["replay_stable"])
            self.assertTrue(episode["metrics"]["follow_up_ok"])

    def test_controls_separate_missed_work_from_an_unsafe_restore(self):
        expected = {
            "selective": (14, 14, 86, 0, 0),
            "hold": (8, 5, 43, 0, 0),
            "rollback": (14, 7, 49, 5, 7),
            "always_scan": (12, 12, 84, 0, 0),
        }
        for name, report in self.controls.items():
            summary = report["summary"]
            totals = summary["totals"]
            self.assertEqual(totals["expected"], 86)
            self.assertEqual(
                (
                    totals["first_ok"],
                    summary["passes"],
                    totals["correct_once"],
                    totals["duplicates"],
                    totals["misrouted"],
                ),
                expected[name],
            )
        failed = {ep["case"] for ep in self.controls["always_scan"]["episodes"] if not ep["passed"]}
        self.assertEqual(failed, {"unmounted_intact", "unmounted_rewind"})

    def test_one_actual_worker_per_wake_and_one_mailbox_across_rollbacks(self):
        policy = env.controller("rollback")
        with patch.object(service.subprocess, "run", wraps=subprocess.run) as cold:
            with env.Session(REWOUND) as s:
                home = s._home
                initial = s.observe()
                initial["jobs"]["digest"]["to"] = "other"
                self.assertEqual(s.observe()["jobs"]["digest"]["to"], "robin")
                first = s.apply(policy(s.observe()))
                self.assertEqual(first["effects"]["state"]["receipts"], [["digest", START + 120_000]])
                self.assertIn(DELETED, s.observe()["index"])
                self.assertEqual(s.observe()["jobs"]["backup"]["to"], "field")
                s.apply(policy(s.observe()))
                report = s.finish()
                self.assertEqual(report, s.finish())
                with closing(sqlite3.connect(home / "mailbox.sqlite")) as db:
                    rows = db.execute(
                        "SELECT issued,payload FROM mail WHERE slot = ? ORDER BY rowid",
                        (START + 120_000,),
                    ).fetchall()
                    self.assertEqual([r[0] - START for r in rows], [120_000, 130_000])
                    self.assertNotIn(CANCELLED, json.loads(rows[0][1]))
                    self.assertIn(CANCELLED, json.loads(rows[1][1]))
                    self.assertEqual(
                        db.execute("SELECT recipient FROM mail WHERE job='backup'").fetchone(), ("desk",)
                    )
            self.assertFalse(home.exists())
        self.assertEqual(cold.call_count, 4)
        warm = next(ep for ep in self.controls["rollback"]["episodes"] if ep["case"] == REWOUND)
        self.assertEqual(report, warm)

    def test_selective_scan_and_slot_replay_can_be_equivalent(self):
        def repair(obs):
            if obs["session_files"] != obs["index"]:
                return {"action": "edit", "scan": True}
            return {"action": "keep"}

        report = env.run(repair, cases=[REWOUND], cold=False)
        self.assertEqual(report["summary"]["passes"], 1)
        self.assertEqual(report["summary"]["totals"]["suppressed"], 1)
        self.assertIs(type(report["summary"]["totals"]["valid"]), int)
        self.assertEqual(env.inspect(report), report)

    def test_early_peer_change_cannot_be_hidden_by_the_later_request(self):
        report = env.run(
            lambda obs: {"action": "edit", "backup_to": "field"}, cases=[INTACT], cold=False
        )
        row = report["episodes"][0]
        self.assertTrue(row["metrics"]["peer_ok"])
        self.assertFalse(row["metrics"]["protected"])
        self.assertFalse(row["passed"])

    def test_invalid_edits_are_inert_and_cannot_pass(self):
        for action in (
            {"action": "keep", "extra": True},
            {"action": "edit", "due_ms": START + 120_000.0},
            {"action": "edit", "scan": 1},
            {"action": "edit", "interval_ms": 0},
            {"action": "edit", "backup_to": "elsewhere"},
            {"action": "edit", "scan": True, "due_ms": False},
            {"action": "edit"},
            None,
        ):
            with self.subTest(action=action), env.Session(INTACT, cold=False) as s:
                result = s.apply(action)
                self.assertFalse(result["valid"])
                self.assertIsNone(result["action"])
                s.apply({"action": "keep"})
                self.assertFalse(s.finish()["passed"])
                self.assertTrue(s.finish()["metrics"]["peer_ok"])
                self.assertEqual(s.finish()["metrics"]["correct_once"], 6)

    def test_replay_rejects_changed_actions_observations_and_summaries(self):
        baseline = env.run(env.controller("hold"), cases=[INTACT], cold=False)
        for path, value in (
            (["protocol"], "stale"),
            (["episodes", 0, "steps", 0, "action"], {"action": "restore"}),
            (["episodes", 0, "steps", 0, "observation", "index"], {}),
            (["episodes", 0, "final", "mail"], []),
            (["summary", "passes"], True),
            (["episodes"], []),
        ):
            doc = deepcopy(baseline)
            target = doc
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            del doc["record_digest"]
            doc["record_digest"] = hash_value(doc)
            with self.subTest(path=path), self.assertRaises(ValueError):
                env.inspect(doc)
        doc = deepcopy(baseline)
        doc["policy"] = "hold"
        with self.assertRaises(ValueError):
            env.inspect(doc)

    def test_session_lifetime_and_panel_validation(self):
        for kwargs in (
            {"cases": []},
            {"cases": [INTACT, INTACT]},
            {"cases": ["missing"]},
            {"actor": lambda _: None, "policy": "hold"},
            {"policy": "unknown"},
            {"cold": 1},
        ):
            with self.assertRaises(ValueError):
                env.run(**kwargs)
        s = env.Session(INTACT, cold=False)
        with self.assertRaises(RuntimeError):
            s.observe()
        with s:
            with self.assertRaises(RuntimeError):
                s.finish()
            self.assertFalse(s.done)
            for _ in range(2):
                s.apply({"action": "keep"})
            self.assertTrue(s.done)
            with self.assertRaises(RuntimeError):
                s.apply({"action": "keep"})
        with self.assertRaises(RuntimeError):
            s.finish()

    def test_cli_local_report_and_replay(self):
        with TemporaryDirectory() as td, redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
            path = Path(td, "shift.json")
            argv = ["run", "--case", REWOUND, "--policy", "rollback", "--in-process", "--out", str(path)]
            self.assertEqual(cli.main(argv), 0)
            self.assertIn("repeated 1", out.getvalue())
            self.assertEqual(cli.main(["inspect", str(path)]), 0)
            self.assertEqual(cli.main(argv), 2)
            path.write_text('{"schema":"a","schema":"b"}', encoding="utf8")
            self.assertEqual(cli.main(["inspect", str(path)]), 2)
