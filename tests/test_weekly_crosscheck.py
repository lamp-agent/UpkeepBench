"""Check the calendar audit against actual service outputs and altered verdicts."""

import copy
import unittest

from scripts.audit_weekly import crosscheck, study


class WeeklyCrosscheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.correct = study.run(cases=["clean", "uncertain-notes"])
        cls.rollback = study.run(policy="rollback", cases=["rewind-all"])

    def test_distinguishes_a_deliberate_pause_from_a_missing_card(self):
        counts = crosscheck(self.correct)
        self.assertEqual(counts["required_pauses"], 1)
        self.assertEqual(counts["recipient_slots"], 52)
        self.assertEqual(counts["messages"], 51)
        self.assertEqual(counts["incorrect_slots"], 0)
        self.assertEqual(counts["missing"], 0)

    def test_catches_a_paired_change_in_target_and_message(self):
        changed = copy.deepcopy(self.correct)
        episode = changed["episodes"][0]
        first = episode["final"]["calendar"][0]
        first["peer_expected"]["to"] = "barn"
        episode["final"]["mail"][0]["to"] = "barn"
        with self.assertRaisesRegex(ValueError, "/target"):
            crosscheck(changed)

    def test_rejects_a_false_pass_and_a_false_failure(self):
        for report in (self.correct, self.rollback):
            changed = copy.deepcopy(report)
            tick = changed["episodes"][0]["final"]["calendar"][5]
            tick["owner_ok"] = not tick["owner_ok"]
            with self.assertRaisesRegex(ValueError, "/day-36/owner"):
                crosscheck(changed)
        counts = crosscheck(self.rollback)
        self.assertEqual(counts["duplicates"], 4)
        self.assertEqual(counts["late"], 4)

    def test_compares_outputs_and_diagnostics_individually(self):
        for name in (
            "duplicates",
            "late",
            "wrong_route",
            "wrong_payload",
            "profile_errors",
        ):
            changed = copy.deepcopy(self.rollback)
            changed["episodes"][0]["metrics"][name] += 1
            with self.assertRaisesRegex(ValueError, name):
                crosscheck(changed)
        changed = copy.deepcopy(self.correct)
        first = changed["episodes"][0]
        first["final"]["probes"]["classic"]["actual"]["plain"] = None
        with self.assertRaisesRegex(ValueError, "classic"):
            crosscheck(changed)

    def test_recipient_success_cannot_override_a_missing_reader(self):
        report = study.run(policy="scanner-only", cases=["clean"])
        self.assertEqual(crosscheck(report)["reader_failures"], 1)
        report["episodes"][0]["passed"] = True
        with self.assertRaisesRegex(ValueError, "contradicts"):
            crosscheck(report)
