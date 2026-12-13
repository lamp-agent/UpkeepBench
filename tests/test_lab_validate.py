import unittest
from dataclasses import replace
from unittest.mock import patch

from upkeepbench.lab import validate
from upkeepbench.lab.catalog import build


class FixtureAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # One reviewed family with an empty replay value and a three-layer repair.
        cls.panel = {k: c for k, c in build(42).items() if c.family == "personal_notices"}

    def test_reviewed_family_and_constant_mutation(self):
        with patch.object(validate, "build", return_value=self.panel):
            result = validate.audit(workers=2)
        self.assertTrue(result["ok"], result["issues"])
        summary = result["summary"]
        self.assertEqual(summary["reference_passed"], 6)
        self.assertEqual(summary["controls_passed"], 2)
        self.assertEqual(summary["drift_rejected"], 2)
        self.assertEqual(summary["untreated_rejected"], 4)
        self.assertEqual(summary["coupled_layers"], 3)
        self.assertEqual(summary["omissions_rejected"], 3)
        self.assertEqual(summary["constant_replay_passed"], 6)
        self.assertEqual(summary["constant_rejected"], 6)
        self.assertEqual(summary["constant_rejected_by_phase"],
                         {"future": 6, "protected": 6, "recurrence": 6})

    def test_distinguishes_complaint_from_observed_output(self):
        panel = dict(self.panel)
        rows = [{"id": k, "family": c.family, "variant": c.variant,
                 "hold_replay_sha256": c.variant if c.variant in ("healthy", "transient") else "a"}
                for k, c in panel.items()]
        self.assertEqual(list(validate._group_issues(panel, rows)), [])
        row = next(r for r in rows if r["variant"] == "memory")
        row["hold_replay_sha256"] = "b"
        key = row["id"]
        panel[key] = replace(panel[key], symptom="A different complaint.")
        self.assertEqual(len(list(validate._group_issues(panel, rows))), 2)

    def test_missing_results_are_not_valid_rejections(self):
        key, case = next((k, c) for k, c in self.panel.items() if c.variant == "memory")
        with patch("upkeepbench.lab.session.execute", return_value=[]):
            row = validate._inspect(key, case, 42)
        self.assertTrue(any("probe list" in p["message"] for p in row["issues"]))

    def test_invalid_worker_count(self):
        for count in (0, 13, True):
            with self.assertRaises(ValueError):
                validate.audit(workers=count)
