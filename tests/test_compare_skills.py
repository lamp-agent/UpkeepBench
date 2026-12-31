"""Compare an interrupted skill update and the later unattended service."""

from __future__ import annotations

import json
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from upkeepbench import skills
from upkeepbench.compare import as_run, compare_runs


class SkillComparisonTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.merged = skills.run(policy="merge", cases=["interrupted"])

    def test_a_whole_restore_hurts_the_peer_and_fails_the_later_audit(self):
        restored = skills.run(policy="rollback", cases=["interrupted"])
        result = compare_runs(self.merged, restored)
        self.assertEqual(result["status"], "regression")
        self.assertEqual(result["summary"]["paths"]["lost"], 1)
        self.assertEqual(result["summary"]["passive"], 1)
        self.assertEqual(result["summary"]["costs"]["candidate"]["calls"], 4)
        self.assertEqual(result["summary"]["costs"]["delta"]["peer_failures"], 14)
        path = result["tasks"]["interrupted"]
        self.assertEqual(path["first_divergence"], "day-30")
        self.assertEqual(path["first_result_change"], "day-30")
        self.assertEqual(path["lost"], ["day-30", "day-45", "day-60"])
        step = result["cases"]["interrupted/day-30"]
        self.assertIn("peer_untouched", step["lost_checks"])
        self.assertTrue(step["same_start"])
        audit = result["cases"]["interrupted/day-60"]
        self.assertEqual(audit["candidate"]["steps"], [])
        self.assertEqual(audit["first_divergence"], {"key": "interrupted/day-30", "turn": 1})
        self.assertFalse(audit["same_start"])
        self.assertTrue(audit["passive"])

    def test_callback_is_not_rerun_and_invalid_contents_stay_out(self):
        calls = []

        def invalid(packet):
            calls.append(packet["day"])
            return {"action": "hold", "unexpected": "DO NOT EXPORT"}

        result = compare_runs(self.merged, skills.run(invalid, cases=["interrupted"]))
        self.assertEqual(calls, [1, 14, 30, 45])
        self.assertEqual(result["tasks"]["interrupted"]["first_divergence"], "day-1")
        self.assertIn("valid", result["cases"]["interrupted/day-1"]["lost_checks"])
        self.assertNotIn("DO NOT EXPORT", json.dumps(result))

    def test_full_replay_covers_terminal_receipts_and_checks_panel(self):
        corrupted = deepcopy(self.merged)
        corrupted["episodes"][0]["final"]["receipts"][0]["actual"]["owner"] = {"status": "off"}
        with self.assertRaisesRegex(ValueError, "replay"):
            as_run(corrupted)
        with self.assertRaisesRegex(ValueError, "panel"):
            compare_runs(self.merged, skills.run(policy="merge", cases=["removed"]))
        with patch("upkeepbench.compare.adapters.import_module", side_effect=ModuleNotFoundError):
            with self.assertRaisesRegex(ValueError, "unavailable"):
                as_run(self.merged)
