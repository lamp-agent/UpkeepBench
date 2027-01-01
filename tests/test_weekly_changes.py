"""Distinguish changes to installed skills from a new model sample."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from scripts import weekly_changes as study
from upkeepbench import joint


class WeeklyEdits(unittest.TestCase):
    def test_move_only_existing_fields_in_each_column(self):
        action = {
            "action": "send",
            "mode": "notes",
            "to": "desk",
            "columns": [
                ["day", "visit.date"],
                ["site"],
                ["visit.duration", "minutes"],
                ["margin"],
            ],
        }
        before = deepcopy(action)
        for arm in ("visit-first", "both"):
            changed = study.edit(action, 22, arm)
            expected = deepcopy(before)
            expected["columns"][0].reverse()
            self.assertEqual(changed, expected)
            self.assertEqual(study.edit(changed, 22, arm), changed)
        self.assertEqual(study.edit(action, 22, "keep-skill"), before)
        self.assertEqual(action, before)

    def test_keep_today_and_skip_only_the_shared_write(self):
        action = {
            "action": "send",
            "today": "plain",
            "to": "van",
            "columns": [["day"], ["site"], ["minutes"]],
        }
        for arm in ("keep-skill", "both"):
            self.assertEqual(
                study.edit(action, 64, arm),
                {"action": "send", "today": "plain", "to": "van"},
            )
            self.assertEqual(study.edit(action, 78, arm), action)
            self.assertEqual(
                study.edit({"action": "review"}, 64, arm), {"action": "review"}
            )
            with self.assertRaises(ValueError):
                study.edit(dict(action, today="notes"), 64, arm)
        with self.assertRaises(ValueError):
            study.edit(action, 64, "unregistered")

    def test_changes_outside_shared_columns_are_rejected(self):
        episode = joint.run(cases=["clean"])["episodes"][0]
        self.assertEqual(study.compare(episode, episode, "recorded"), [])
        for key in ("jobs", "profile", "receipts", "snapshot"):
            modified = deepcopy(episode)
            modified["final"]["calendar"][-1]["state"][key] = None
            with self.assertRaises(ValueError):
                study.compare(episode, modified, "recorded")
        modified = deepcopy(episode)
        modified["final"]["mail"][-1]["to"] = "another route"
        with self.assertRaises(ValueError):
            study.compare(episode, modified, "recorded")

    def test_no_skipped_or_extra_decisions(self):
        def one(actor, **_):
            actor({"day": 1})

        step = {"action": {"action": "ask"}, "day": 1}
        with patch.object(study.joint, "run", side_effect=one):
            for steps in ([], [step, step], [dict(step, day=15)]):
                with self.assertRaises(ValueError):
                    study.replay(
                        {"episodes": [{"steps": steps}], "cold": False}, "both"
                    )

    def test_all_slots_including_regressions_and_nonadditive_cases(self):
        data = json.loads(study.SNAPSHOT.read_bytes())
        self.assertEqual(data["failure_bit_order"], list(study.ARMS))
        patterns = data["failure_patterns"]
        self.assertEqual(sum(patterns.values()), 338)
        self.assertEqual(patterns["1110"], 33)
        self.assertEqual(patterns["1011"], 2)
        for index, (arm, count) in enumerate(
            zip(study.ARMS, (197, 120, 181, 73), strict=True)
        ):
            actual = data["arms"][arm]
            self.assertEqual(actual["mailbox"]["incorrect_slots"], count)
            self.assertEqual(
                sum(n for k, n in patterns.items() if k[index] == "1"), count
            )
            self.assertEqual(
                197 - actual["recovered"] + len(actual["new_failures"]), count
            )
        both = data["arms"]["both"]
        self.assertEqual(both["new_failures"], [["uncertain-plain", 71, "owner"]])
        self.assertEqual(both["passed"], ["signed-plain", "uncertain-notes"])
        self.assertIn("lost-plain", both["all_slots_correct"])


if __name__ == "__main__":
    unittest.main()
