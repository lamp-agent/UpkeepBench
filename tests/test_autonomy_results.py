import unittest
from copy import deepcopy
from unittest.mock import patch

from upkeepbench.autonomy import pilot, results, study


class AutonomyResultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reports = {}
        cls.docs = {}
        for name, args in results.SUBRUNS.items():
            design = pilot.plan(*args)
            doc = {
                "design": design,
                "identity": {
                    "device": "cpu",
                    "weights_sha256": "a" * 64,
                    "server": "fixture",
                },
            }
            cls.docs[name] = doc
            cls.reports[name] = study.run(
                policy="prompted", selection=design["selection"]
            )["episodes"]

    def test_differences_are_paired_on_identical_inputs(self):
        rows = self.reports["all"]
        contrast = results.comparison(rows, rows, cues=("ordinary", "signal"))
        self.assertEqual((contrast["gains"], contrast["losses"]), (60, 0))
        self.assertEqual(contrast["cue_unchanged"]["pairs"], 108)
        self.assertEqual(contrast["cue_unchanged"]["action_changes"], 0)
        self.assertEqual(contrast["cue_changed"]["gains"], 60)
        self.assertEqual(len(contrast["by_service"]), 12)

    def test_changed_actions_can_preserve_outcome(self):
        original = study.run(policy="selective")["episodes"]
        other = study.run(policy="ask_first")["episodes"]
        delta = results.comparison(original, other)
        self.assertEqual(delta["both"], 126)
        self.assertGreater(delta["action_changes"], 0)
        self.assertEqual(delta["net_range"], [0, 0])

    def test_wrong_pairing_rejected(self):
        rows = self.reports["repeat"]
        for wrong in (rows + [rows[0]], rows[1:]):
            with self.assertRaises(ValueError):
                results.comparison(rows, wrong)
        self.assertEqual(results.comparison(rows, rows[::-1])["action_changes"], 0)

    def test_same_policy_different_device_is_not_a_repeat(self):
        docs = deepcopy(self.docs)
        docs["repeat"]["identity"]["device"] = "cuda"
        outcomes = [(self.reports[name], {}) for name in results.SUBRUNS]
        with patch.object(results, "summarize", side_effect=outcomes):
            data = results.analyze(docs)
        row = data["runs"]["all"]
        self.assertEqual(row["calibration"]["ordinary"]["episodes"], 42)
        self.assertEqual(row["extension"]["ordinary"]["episodes"], 126)
        self.assertFalse(data["matched"]["repeat"]["same_backend"])
        self.assertEqual(data["matched"]["repeat"]["action_changes"], 0)
        self.assertEqual(data["matched"]["rotate"]["pairs"], 126)

    def test_mixed_weights_incomplete_and_wrong_panels(self):
        docs = deepcopy(self.docs)
        with patch.object(results, "summarize", return_value=(self.reports["all"], {})):
            docs["repeat"]["identity"]["weights_sha256"] = "b" * 64
            with self.assertRaisesRegex(ValueError, "mix models"):
                results.analyze(docs)
            docs["repeat"] = docs["reverse"]
            with self.assertRaisesRegex(ValueError, "selection"):
                results.analyze(docs)
            del docs["repeat"]
            with self.assertRaisesRegex(ValueError, "three matched"):
                results.analyze(docs)
