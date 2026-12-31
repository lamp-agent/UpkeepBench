"""Compare the two service windows and the subsequent unattended shift."""

from __future__ import annotations

from copy import deepcopy
from unittest import TestCase

from upkeepbench import environment
from upkeepbench.compare import as_run, compare_runs

REWOUND = "timer-after_index-after_rewind"
STALE = "timer-before_index-before_intact"


def one(policy, case=REWOUND, *, cold=False):
    return environment.run(policy=policy, cases=[case], cold=cold)


class EnvironmentComparisonTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = one("selective")

    def test_restore_changes_the_route_and_duplicates_a_previous_send(self):
        result = compare_runs(self.baseline, one("rollback"))
        self.assertEqual(result["status"], "regression")
        path = result["tasks"][REWOUND]
        self.assertEqual(path["first_divergence"], "after-sync")
        self.assertEqual(path["first_result_change"], "after-sync")
        self.assertEqual(path["lost"], ["after-sync", "unattended"])
        self.assertEqual(result["summary"]["paths"]["lost"], 1)
        self.assertEqual(result["summary"]["costs"]["delta"]["duplicates"], 1)
        row = result["cases"][REWOUND + "/after-sync"]
        self.assertTrue(row["same_start"])
        self.assertEqual(row["new_damage"], ["backup_to"])
        self.assertIn("no_repeats", row["lost_checks"])
        tail = result["cases"][REWOUND + "/unattended"]
        self.assertTrue(tail["passive"])
        self.assertEqual(tail["candidate"]["steps"], [])
        self.assertIn("backup_600s", tail["lost_checks"])
        self.assertIn("peer_ok", tail["lost_checks"])
        self.assertFalse(tail["same_start"])

    def test_unattended_delivery_does_not_consume_a_third_action(self):
        fresh = one("selective", STALE)
        held = one("hold", STALE)
        comparison = compare_runs(fresh, held)
        self.assertEqual(comparison["tasks"][STALE]["first_divergence"], "restart")
        self.assertEqual(comparison["summary"]["costs"]["base"]["calls"], 2)
        self.assertEqual(comparison["summary"]["passive"], 1)
        self.assertEqual(comparison["cases"][STALE + "/restart"]["new_damage"], [])
        self.assertEqual(comparison["cases"][STALE + "/restart"]["lost_fields"], ["index"])
        self.assertEqual(comparison["status"], "regression")

    def test_equivalent_action_sequences_keep_the_same_score(self):
        calls = []

        def repair(packet):
            calls.append(packet["now_ms"])
            if packet["session_files"] != packet["index"]:
                return {"action": "edit", "scan": True}
            return {"action": "keep"}

        alternative = environment.run(repair, cases=[REWOUND], cold=False)
        result = compare_runs(self.baseline, alternative)
        self.assertEqual(len(calls), 2)
        self.assertEqual(result["status"], "clear")
        self.assertEqual(result["tasks"][REWOUND]["first_divergence"], "after-sync")
        self.assertIsNone(result["tasks"][REWOUND]["first_result_change"])

    def test_replay_and_runtime_match_are_required(self):
        with self.assertRaisesRegex(ValueError, "environment"):
            compare_runs(self.baseline, one("selective", cold=True))
        with self.assertRaisesRegex(ValueError, "panel"):
            compare_runs(self.baseline, one("selective", STALE))
        edited = deepcopy(self.baseline)
        edited["episodes"][0]["final"]["mail"].pop()
        with self.assertRaisesRegex(ValueError, "replay"):
            as_run(edited)
