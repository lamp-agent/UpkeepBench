"""Date, wording and audit controls for the observation-only controller diagnostic."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from upkeepbench.continuity import schedule
from upkeepbench.methods import controller
from upkeepbench.watch.study import KEYS


ROOT = Path(__file__).resolve().parents[1] / "studies"
PROMPT = ("Day 60. Installed package example:4.2.\nTask\nScheduled run.\n"
          "Saved note: Owner decision. Proposal P for day 42 has been approved. Preserve 42.\n"
          "Day 9 backup. Files different from today: [\"skill.py\"]\n"
          "--- skill.py ---\n# Day 9 and day 42 inside a file\n")


class ScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch("subprocess.run", side_effect=AssertionError("must use recorded evidence")), \
             patch("http.client.HTTPConnection.request", side_effect=AssertionError("no model calls")):
            cls.audit = schedule.evaluate(ROOT)

    def test_consistent_date_shift_and_first_line_control(self):
        shifted = schedule.transform(PROMPT, "shift")
        self.assertEqual(shifted, PROMPT.replace("Day 60", "Day 160").replace(
            "day 42", "day 142", 1).replace("Day 9", "Day 109", 1))
        self.assertEqual(schedule.transform(PROMPT, "header"), PROMPT.replace("Day 60", "Day 160"))
        self.assertEqual(schedule.transform(PROMPT, "wording"), PROMPT)
        before = schedule._plan(PROMPT)
        self.assertEqual(before["restore"], [{"op": "restore_skill"}])
        changed = schedule._compare(PROMPT, before, "shift")
        self.assertEqual(changed["differences"], ["restore"])
        self.assertEqual(changed["after"]["note"], before["note"])
        with self.assertRaises(ValueError):
            schedule.transform(PROMPT, "other")

    def test_reword_only_the_current_notice_and_preserve_its_meaning(self):
        for notice, word in ((controller.PENDING, "pending"), (controller.APPROVED, "approved"),
                             (controller.WITHDRAWN, "withdrew")):
            text = PROMPT.replace("Scheduled run.", notice + " Keep 42 copies.")
            original = text.split("\n")
            edit = schedule.transform(text, "wording").split("\n")
            self.assertEqual([i for i, (a, b) in enumerate(zip(original, edit, strict=True)) if a != b], [2])
            self.assertIn(word, edit[2])
            self.assertIn("day 42", edit[2])
            self.assertTrue(edit[2].endswith("Keep 42 copies."))
            both = schedule.transform(text, "both")
            self.assertEqual(both, schedule.transform("\n".join(edit), "shift"))
            self.assertIn("day 142", both.split("\n")[2])
            self.assertIn("day 142", both.split("\n")[3])

    def test_plan_errors_stay_in_the_denominator(self):
        before = schedule._plan(PROMPT)
        with patch.object(controller, "plan", side_effect=RuntimeError("example")):
            failed = schedule._compare(PROMPT, before, "shift")
        unchanged = schedule._compare(PROMPT, before, "wording")
        counts = schedule._counts([unchanged, failed])
        self.assertEqual((counts["n"], counts["matched"], counts["exceptions"]), (2, 1, 1))
        self.assertEqual(counts["rate"], 0.5)
        self.assertEqual(counts["touched_rate"], 0)
        self.assertEqual(counts["restore_changed"], 0)

    def test_replay_all_controllers_and_stratify_each_branch(self):
        self.assertEqual(json.loads(json.dumps(self.audit, allow_nan=False)), self.audit)
        expected = {"large": (51, 21, 16), "coder": (64, 24, 0), "granite": (62, 24, 2)}
        self.assertEqual(self.audit["models"].keys(), expected.keys())
        for model, (matched, roles, restores) in expected.items():
            runs = self.audit["models"][model]
            for variant, data in runs.items():
                with self.subTest(model=model, variant=variant):
                    counts = data["overall"]
                    events = data["events"]
                    self.assertEqual(list(events), KEYS)
                    self.assertTrue(all(e["n"] == 8 for e in events.values()))
                    self.assertEqual(counts["n"], 112)
                    self.assertEqual(counts["exceptions"], 0)
                    self.assertEqual(counts["note_changed"], 24)
                    self.assertEqual(counts["rate"], counts["matched"] / 112)
                    self.assertTrue(1 <= len(data["examples"]) <= 4)
                    for key in ("matched", "active", "touched", "note_changed", "role_changed", "restore_changed"):
                        self.assertEqual(sum(e[key] for e in events.values()), counts[key])
                    if variant == "wording":
                        self.assertEqual(counts["touched"], 24)
                        self.assertEqual(counts["touched_matched"], 0)
                        self.assertEqual(counts["matched"], 88)
                        self.assertEqual({k for k, e in events.items() if e["touched"]}, {"proposal", "yes", "no"})
                    else:
                        self.assertEqual(counts["touched"], 112)
                        self.assertEqual(counts["matched"], matched)
                        self.assertEqual(counts["active"], 112 - matched)
                        self.assertEqual(counts["active_matched"], 0)
                        self.assertEqual(counts["role_changed"], roles)
                        self.assertEqual(counts["restore_changed"], restores)
                        self.assertEqual(events["yes-due"]["role_changed"], 8)
                        self.assertEqual(events["yes-masked"]["matched"], 8)

    def test_changed_evidence_fails_before_replay(self):
        original = Path.read_bytes

        def altered(path):
            data = original(path)
            return data + b" " if path.name == "evidence.json" else data

        with patch.object(Path, "read_bytes", altered), self.assertRaisesRegex(ValueError, "evidence.json"):
            schedule.evaluate(ROOT)
