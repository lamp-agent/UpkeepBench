"""The weekly comparison distinguishes the issue date from the affected mailbox slot."""

from __future__ import annotations

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from upkeepbench import joint
from upkeepbench.compare import as_run, compare_runs, pair_runs
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical


class JointComparisonTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = joint.run(policy="selective", cases=["rewind-all"])

    def test_restore_damages_earlier_slots_without_dating_the_action_to_them(self):
        other = joint.run(policy="rollback", cases=["rewind-all"])
        result = compare_runs(self.base, other)
        totals = result["summary"]
        self.assertEqual(result["status"], "regression")
        self.assertEqual((totals["cases"], totals["passive"]), (14, 7))
        self.assertEqual(totals["paths"]["lost"], 1)
        self.assertEqual(totals["lost"], 6)
        self.assertEqual(totals["calendar"]["lost"], 8)
        for name, actual in totals["costs"]["candidate"].items():
            if name in other["summary"]:
                self.assertEqual(actual, other["summary"][name], name)
        history = result["tasks"]["rewind-all"]
        self.assertEqual(history["first_divergence"], "day-50")
        self.assertEqual(history["first_result_change"], "day-50")
        self.assertEqual(history["first_failure"]["candidate"], "day-50")
        self.assertEqual(history["calendar"]["lost"], ["day-36", "day-43", *history["lost"]])
        start = result["cases"]["rewind-all/day-36"]
        self.assertIsNone(start["first_divergence"])
        self.assertEqual(start["outcome"], "both")
        restore = result["cases"]["rewind-all/day-50"]
        self.assertEqual(restore["first_divergence"], {"key": "rewind-all/day-50", "turn": 2})
        self.assertEqual(restore["new_damage"], ["peer_mode", "peer_to"])
        self.assertEqual(restore["cost_delta"]["duplicates"], 4)
        self.assertIn("no_late_owner_day_36", restore["lost_checks"])
        self.assertIn("no_late_peer_day_43", restore["lost_checks"])
        later = result["cases"]["rewind-all/day-57"]
        self.assertFalse(later["same_start"])
        self.assertEqual(later["new_damage"], [])
        self.assertEqual(later["candidate"]["steps"], [])
        self.assertEqual(later["first_divergence"], restore["first_divergence"])

    def test_scanner_only_change_surfaces_at_final_probe_without_an_extra_dispatch(self):
        other = joint.run(policy="scanner-only", cases=["rewind-all"])
        result = compare_runs(self.base, other)
        self.assertEqual(result["status"], "regression")
        self.assertEqual(result["summary"]["paths"]["lost"], 1)
        self.assertEqual(
            result["summary"]["calendar"], {"both": 13, "lost": 0, "gained": 0, "neither": 0}
        )
        self.assertEqual(result["summary"]["costs"]["delta"]["reader_failures"], 1)
        self.assertEqual(result["summary"]["costs"]["delta"]["sent"], 0)
        task = result["tasks"]["rewind-all"]
        self.assertEqual(task["first_divergence"], "day-78")
        self.assertEqual(task["first_result_change"], "day-90")
        self.assertEqual(task["first_failure"]["candidate"], "day-90")
        self.assertEqual(task["lost"], ["day-90"])
        edit = result["cases"]["rewind-all/day-78"]
        self.assertTrue(edit["same_start"])
        self.assertEqual(edit["first_divergence"], {"key": "rewind-all/day-78", "turn": 2})
        self.assertIsNone(edit["first_result_change"])
        delivery = result["cases"]["rewind-all/day-85"]
        self.assertTrue(delivery["candidate"]["checks"]["passed"])
        self.assertIsNone(delivery["first_result_change"])
        audit = result["cases"]["rewind-all/day-90"]
        self.assertEqual(audit["first_divergence"], edit["first_divergence"])
        self.assertEqual(audit["first_result_change"], "rewind-all/day-90")
        self.assertTrue(audit["passive"])
        self.assertFalse(audit["same_start"])
        self.assertEqual(audit["candidate"]["steps"], [])
        self.assertEqual(audit["candidate"]["costs"]["sent"], 0)
        self.assertEqual(audit["candidate"]["costs"]["calls"], 0)
        self.assertTrue(audit["candidate"]["checks"]["scanner"])
        self.assertEqual(audit["lost_checks"], ["classic", "classic_notes", "classic_plain", "passed"])

    def test_shorter_first_action_changes_a_later_unattended_delivery(self):
        delayed = joint.run(policy="delay", cases=["rewind-all"])
        result = compare_runs(delayed, self.base)
        self.assertEqual(result["status"], "clear")
        self.assertEqual(result["tasks"]["rewind-all"]["gained"], ["day-50", "day-57"])
        self.assertEqual(result["summary"]["calendar"]["gained"], 2)
        first = result["cases"]["rewind-all/day-50"]
        self.assertEqual(first["first_divergence"]["turn"], 1)
        self.assertTrue(first["same_start"])
        self.assertFalse(first["same_requests"])
        self.assertEqual(first["cost_delta"]["checks"], 1)
        self.assertEqual(first["cost_delta"]["skill_changes"], 1)
        self.assertEqual(result["summary"]["costs"]["delta"]["duplicates"], 0)

    def test_one_question_three_calls_and_no_raw_invalid_action(self):
        select = joint.controller("selective")

        def client(packet):
            if packet["day"] == 78:
                return {"action": "send", "mode": "raw client answer"}
            return select(packet)

        doc = joint.run(actor=client, cases=["lost-notes"])
        with patch("upkeepbench.joint.study.controller", side_effect=AssertionError):
            verified = as_run(doc)
        self.assertEqual(verified.actor["type"], "client")
        same = pair_runs(verified, verified)
        self.assertEqual(same["status"], "clear")
        self.assertNotIn("raw client answer", canonical(same))
        calls = same["cases"]["lost-notes/day-15"]["candidate"]["costs"]
        self.assertEqual((calls["calls"], calls["questions"], calls["checks"]), (3, 1, 1))
        late = same["cases"]["lost-notes/day-78"]["candidate"]
        self.assertFalse(late["checks"]["valid"])
        self.assertEqual(late["steps"][0]["action"], {"action": "invalid"})

    def test_replay_rejects_spoofed_mailbox_even_with_a_new_digest(self):
        forged = deepcopy(self.base)
        forged["episodes"][0]["final"]["mail"].pop()
        del forged["record_digest"]
        forged["record_digest"] = hash_value(forged)
        with self.assertRaisesRegex(ValueError, "replay"):
            as_run(forged)

    def test_cold_history_cannot_be_paired_with_an_in_process_history(self):
        other = joint.run(policy="selective", cases=["rewind-all"], cold=True)
        with self.assertRaisesRegex(ValueError, "environment"):
            compare_runs(self.base, other)

    def test_missing_module_is_a_controlled_error(self):
        with patch("upkeepbench.compare.adapters.import_module", side_effect=ModuleNotFoundError):
            with self.assertRaisesRegex(ValueError, "joint comparison is unavailable"):
                as_run(self.base)
