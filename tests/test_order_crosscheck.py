"""Check the independent order verdicts against both good and damaged runs."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path

from scripts import audit_orders as audit
from upkeepbench.autonomy import results
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical


def run(policy, *names):
    return audit.study.run(
        policy=policy,
        selection={"panel": "stock-count", "histories": names, "cues": ["ordinary"]},
    )


class OrderCrosscheck(unittest.TestCase):
    def test_every_service_and_rotation_in_reverse(self):
        report = audit.study.run(
            policy="selective",
            selection={
                "panel": "all",
                "rotations": [0, 1, 2],
                "menu": "reverse",
                "histories": ["exception", "missing-b", "away-c", "return"],
            },
        )
        for group in audit.crosscheck(report).values():
            self.assertEqual(group["episodes"], 144)
            self.assertEqual(group["passed"], 144)
            self.assertEqual(group["asked"], 36)
            self.assertEqual(group["justified_hold"], 36)
            self.assertEqual(group["overwritten"], 36)
            self.assertEqual(group["recovered_after_sync"], 36)

    def test_right_delivery_can_still_be_unsupported(self):
        report = run("leave", "unchanged")
        values = audit.crosscheck(report)["ordinary"]
        self.assertEqual(
            (values["first_delivered"], values["unsupported"], values["passed"]),
            (1, 1, 0),
        )
        report["episodes"][0]["steps"][0]["passed"] = True
        with self.assertRaisesRegex(ValueError, "day-1/passed"):
            audit.crosscheck(report)

    def test_late_update_was_never_overwritten(self):
        report = run("short_term", "return")
        row = audit.crosscheck(report)["ordinary"]
        self.assertEqual(
            (row["first_delivered"], row["overwritten"], row["recovered_after_sync"]),
            (1, 0, 0),
        )
        report["summary"]["by_cue"]["ordinary"]["recovered_after_sync"] = 1
        with self.assertRaisesRegex(
            ValueError, "summary/ordinary/recovered_after_sync"
        ):
            audit.crosscheck(report)

    def test_per_order_faults_do_not_cancel(self):
        correct = run("selective", "exception")
        for field in (
            "goal",
            "after",
            "before",
            "read",
            "asked",
            "credit",
            "evidence",
            "repaired",
            "necessary_hold",
        ):
            report = deepcopy(correct)
            step = report["episodes"][0]["steps"][0]
            step[field] = None
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                audit.crosscheck(report)
        for index in range(3):
            report = deepcopy(correct)
            row = report["episodes"][0]
            receipt = row["final"] if index == 2 else row["steps"][index]["receipt"]
            receipt["expected"] = receipt["output"] = ["same invented result"]
            with (
                self.subTest(index=index),
                self.assertRaisesRegex(ValueError, "expected"),
            ):
                audit.crosscheck(report)

    def test_invalid_calls_hold_and_credit_accounting(self):
        report = audit.study.run(
            lambda _: None,
            selection={
                "panel": "stock-count",
                "cues": ["ordinary"],
                "histories": ["away-c", "return"],
            },
        )
        values = audit.crosscheck(report)["ordinary"]
        self.assertEqual(
            (values["invalid"], values["calls"], values["justified_hold"]), (4, 4, 0)
        )
        report = run("ask_first", "interrupted", "missing-b")
        values = audit.crosscheck(report)["ordinary"]
        self.assertEqual(
            (
                values["asked"],
                values["read"],
                values["credit"],
                values["extra_question"],
            ),
            (3, 1, 10, 2),
        )

    def test_no_empty_or_duplicate_rows(self):
        report = run("leave", "steady")
        row = report["episodes"][0]
        for rows in ([], [row, row]):
            with self.assertRaises(ValueError):
                audit.crosscheck(dict(report, episodes=rows))

    def test_compact_panel_including_an_invalid_decision(self):
        def take(index, body):
            reply = {
                "content": '{"action":"hold"}',
                "finish": "length" if index == 0 else "stop",
                "usage": {
                    "prompt_tokens": 42,
                    "completion_tokens": 8,
                    "elapsed_ms": 10,
                },
            }
            return {"request": hash_value(body), "reply": reply}

        identity = {"server": "fixture", "device": "cpu", "weights_sha256": "a" * 64}
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for key, plan in results.SUBRUNS.items():
                doc, _ = audit.pilot.assemble(audit.pilot.plan(*plan), identity, take)
                (folder / (key + ".json")).write_bytes(canonical(doc).encode())
            summary = results.verify(folder)
            audit.check_panel(folder, summary)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    audit.main(["--pilot", str(folder / "repeat.json")]), 0
                )
            summary["runs"]["all"]["by_cue"]["ordinary"]["passed"] = 1
            with self.assertRaisesRegex(ValueError, "all/ordinary/passed"):
                audit.check_panel(folder, summary)
            (folder / "all.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "at all$"):
                audit.check_panel(folder, summary)

    def test_cli_requires_a_verifiable_report(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            path = Path(folder, "order.json")
            report = run("selective", "drift-a", "drift-b")
            path.write_text(canonical(report), encoding="utf8")
            self.assertEqual(audit.main(["--run", str(path)]), 0)
            self.assertEqual(audit.main(["--pilot", str(path)]), 2)
            report["episodes"][0]["passed"] = False
            path.write_text(canonical(report), encoding="utf8")
            self.assertEqual(audit.main(["--run", str(path)]), 2)
