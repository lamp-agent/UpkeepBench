"""End-to-end checks for the public seed-42 benchmark and submission format."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from upkeepbench.__main__ import read_submission
from upkeepbench.core import VARIANTS
from upkeepbench.grading import grade
from upkeepbench.suite import catalogue, control, observation


SEED = 42


class GradingTests(unittest.TestCase):
    def setUp(self):
        self.cases = catalogue(SEED)
        self.blank = {key: {} for key in self.cases}

    def test_replay_and_durable_use_only_faults(self):
        patches = {key: control(c, "replay") for key, c in self.cases.items()}
        report = grade(SEED, patches)
        archive = report["family"]["archive"]
        # At seed 42, the minimum replay edits fix four incidents but
        # three break other workflows. Neither control belongs in the four.
        self.assertEqual(archive["replay_on_faults"], 1)
        self.assertEqual(archive["durable_on_faults"], 1 / 4)
        self.assertEqual(archive["regression"], 3 / 6)
        self.assertEqual(archive["joint"], 3 / 6)
        self.assertEqual(archive["all_six"], 0)
        self.assertEqual(report["macro"]["replay_on_faults"], 1)
        self.assertLess(report["macro"]["durable_on_faults"], 1)

    def test_one_changed_control_costs_one_whole_family(self):
        patches = {key: control(c, "reference") for key, c in self.cases.items()}
        for key, case in self.cases.items():
            if case.family == "ledger" and case.variant in ("healthy", "transient"):
                old = case.state["memory"]["monthly"]
                other = next(v for v in case.choices["memory.monthly"] if v != old)
                # Writing the existing value is not drift.
                patches[key] = {"memory.monthly": other if case.variant == "healthy" else old}
        report = grade(SEED, patches)
        families = len({c.family for c in self.cases.values()})
        self.assertEqual(report["family"]["ledger"]["control_drift"], 1 / 2)
        self.assertEqual(report["family"]["ledger"]["all_six"], 0)
        self.assertEqual(report["macro"]["durable_on_faults"], 1)
        self.assertAlmostEqual(report["macro"]["control_drift"], 1 / (2 * families))
        self.assertAlmostEqual(report["macro"]["joint"], 1 - 1 / len(self.cases))
        self.assertAlmostEqual(report["macro"]["all_six"], 1 - 1 / families)
        self.assertAlmostEqual(report["joint_by_variant"]["healthy"], 1 - 1 / families)
        self.assertEqual(report["joint_by_variant"]["transient"], 1)

    def test_submission_requires_exact_id_set_and_valid_edits(self):
        key = next(iter(self.cases))
        missing = self.blank.copy()
        del missing[key]
        for patches in (missing, {**self.blank, "foreign": {}}, {**missing, "foreign": {}}):
            with self.assertRaisesRegex(ValueError, "ID mismatch"):
                grade(SEED, patches)
        path = next(iter(self.cases[key].choices))
        for patch in ({"other.key": "unused"}, {path: False}, {path: "not-an-option"}):
            with self.assertRaisesRegex(ValueError, key):
                grade(SEED, {**self.blank, key: patch})

    def test_reject_ambiguous_or_malformed_jsonl(self):
        row = '{"id":"a","patch":{}}'
        invalid = [
            (row + "\n" + row, "duplicate episode"),
            ('{"id":"a","id":"b","patch":{}}', "duplicate JSON key"),
            ('{"id":"a","patch":{"x":"1","x":"2"}}', "duplicate JSON key"),
            ('{"id":"a","patch":{},"extra":1}', "expected an id"),
            ('{"id":0,"patch":{}}', "expected an id"),
            ('{"id":"a","patch":[]}', "expected an id"),
            ('{"id":"a"}', "expected an id"),
            ('[]', "expected an id"),
        ]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "entries.jsonl"
            for line, error in invalid:
                with self.subTest(line=line), self.assertRaisesRegex(ValueError, error):
                    path.write_text(line, encoding="utf-8")
                    read_submission(path)

    def test_public_export_to_score_matches_independent_run(self):
        def cli(*args):
            return subprocess.run(
                [sys.executable, "-B", "-m", "upkeepbench", *args, "--seed", str(SEED)],
                cwd=Path(__file__).resolve().parents[1],
                env={**os.environ, "PYTHONHASHSEED": "731", "PYTHONIOENCODING": "utf-8"},
                capture_output=True, encoding="utf-8", check=True, timeout=60,
            )

        with TemporaryDirectory() as folder:
            dest = Path(folder) / "export"
            cli("export", dest)
            lines = (dest / "observations.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(line) for line in lines],
                             [{"id": k, **observation(c)} for k, c in self.cases.items()])
            submission = dest / "submission.jsonl"
            self.assertEqual(read_submission(submission), self.blank)
            result = dest / "report.json"
            run = cli("score", submission, "--report", result)
            self.assertIn("seed=42", run.stdout)
            report = json.loads(result.read_text(encoding="utf-8"))

        # Run the same settings from a different interpreter and input order.
        self.assertEqual(report, grade(SEED, dict(reversed(self.blank.items()))))
        self.assertEqual(report["seed"], SEED)
        self.assertEqual(report["n"], len(self.cases))
        self.assertEqual(set(report["joint_by_variant"]), set(VARIANTS))
        self.assertAlmostEqual(report["macro"]["joint"], 2 / 6)
        self.assertEqual(report["macro"]["all_six"], 0)
        self.assertEqual(report["macro"]["control_drift"], 0)
        self.assertEqual(report["macro"]["edits_per_case"], 0)


if __name__ == "__main__":
    unittest.main()
