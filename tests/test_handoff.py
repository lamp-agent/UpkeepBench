"""A complete set of public examples still leaves external review open."""

import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from scripts import rehearse_handoff as demo
from upkeepbench import __version__, validation
from upkeepbench.release import current_protocol


class Handoff(unittest.TestCase):
    def test_constructed_examples_reproduce_published_risk_comparison(self):
        inventory = {"package_version": __version__, "protocol_id": current_protocol()}
        plan = demo.predictions(inventory)
        nonce = "1e" * 32
        receipt = validation.freeze(plan, nonce=nonce)
        data = demo.outcomes(receipt)
        report = validation.evaluate(plan, data, receipt=receipt, nonce=nonce)
        checked = validation.check_summary(report, receipt=receipt)
        self.assertEqual(checked["kind"], "constructed")
        row = checked["endpoints"]["any"]
        self.assertEqual((row["paired_roots"], row["paired"]), (2, 3))
        self.assertEqual(
            (row["first_brier"], row["full_brier"], row["delta"]), (0.5, 0.5, 0)
        )
        self.assertEqual(row["baseline_brier"], 0.25)
        self.assertIsNone(row["inference"]["interval"])

    def test_local_run_never_counts_as_a_complete_packet(self):
        inventory = {"source_checked": True}
        result = {
            "inventory": inventory,
            "pending": ["unseen_evaluation", "real_followup", "documentation"],
            "packet_complete": False,
            "state": "evidence_missing",
            "checks": {
                "reproduction": "receipt_replayed",
                "unseen_evaluation": "rehearsal_only",
                "real_followup": "constructed_example_only",
                "documentation": "missing",
            },
        }
        demo.check_status(result, inventory)
        for key, value in (
            ("packet_complete", True),
            ("state", "human_review_required"),
            ("pending", ["documentation"]),
            ("inventory", {"source_checked": False}),
            (
                "checks",
                {**result["checks"], "real_followup": "followup_summary_matched"},
            ),
        ):
            with self.subTest(field=key), self.assertRaises(ValueError):
                demo.check_status({**result, key: value}, inventory)

    def test_expect_the_missing_evidence_exit_only(self):
        for code in (0, 1, 2):
            process = CompletedProcess([], code, stdout=b"{}")
            with patch.object(demo.subprocess, "run", return_value=process) as run:
                args = (Path("elsewhere"), "release", "status", "--require-evidence")
                if code == 1:
                    self.assertEqual(demo.invoke(*args, expected=1), b"{}")
                else:
                    with self.assertRaises(ValueError):
                        demo.invoke(*args, expected=1)
                self.assertEqual(
                    run.call_args.args[0][1:4], ["-I", "-m", "upkeepbench.release"]
                )


if __name__ == "__main__":
    unittest.main()
