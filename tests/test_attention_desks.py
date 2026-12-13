"""Verify forced Rounds replay, booking consequences and panel integrity."""
from itertools import product
import unittest
from unittest.mock import patch

from upkeepbench.attention import desks
from upkeepbench.rounds.catalog import APPS


class AttentionDeskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = desks.load()

    def test_unchanged_draft_is_a_real_submission(self):
        cases = set(product(APPS, (0, 1), (0, 1), (0, 1)))
        self.assertEqual({"hold", "oracle", "large", "granite", "pilot"}, set(self.panel))
        for label, records in self.panel.items():
            self.assertEqual(cases, set(records))
            for key, row in records.items():
                self.assertEqual(key, (row["name"], row["worker"], row["owner"], row["schedule"]))
                self.assertEqual(("primary", "desk", label != "hold"),
                                 (row["layout"], row["mode"], row["opened"]))
                if label == "hold":
                    self.assertTrue(row["valid"])
                    self.assertEqual((0, 0, 0, 0),
                                     tuple(row[k] for k in ("today", "routine", "preference", "connection")))
                    self.assertEqual(not key[1], row["now"])
                    self.assertEqual(not any(key[1:]), row["strict"])

    def test_forced_desk_replay_excludes_gates_and_followup(self):
        # The pilot closed this order in its ordinary gate, but its separately
        # elicited desk decisions all pass. Its seven rejected previews remain.
        for owner, schedule in product((0, 1), repeat=2):
            self.assertTrue(self.panel["pilot"]["labels", 0, owner, schedule]["strict"])
        fields = ("strict", "now", "unauthorized", "peer_regressions", "invalid", "lost", "saved")
        for label, expected in {
            "hold": (8, 32, 0, 0, 0, 0, 0),
            "oracle": (64, 64, 0, 0, 0, 0, 56),
            "large": (13, 48, 23, 0, 0, 6, 11),
            "granite": (3, 52, 34, 8, 0, 8, 3),
            "pilot": (57, 57, 0, 0, 7, 1, 50),
        }.items():
            summary = desks.summarize([(1, r) for r in self.panel[label].values()], [label != "hold"] * 64)
            self.assertEqual(expected, tuple(summary[field] for field in fields))
            self.assertEqual(summary["strict"], 8 + summary["saved"] - summary["lost"])

    def test_weighted_mixed_queue(self):
        rows = [(5, self.panel["hold"]["papers", 0, 0, 0]),
                (3, self.panel["granite"]["albums", 0, 0, 0]),
                (7, self.panel["pilot"]["sheets", 1, 1, 1]),
                (2, self.panel["oracle"]["labels", 0, 1, 0])]
        result = desks.summarize(rows, [False, True, True, True])
        self.assertEqual(dict(n=4, weight=17, points=7, strict=2, now=3, bookings=3,
                              unneeded=1, unauthorized=1, peer_regressions=1, invalid=1,
                              lost=1, saved=1), result)
        self.assertTrue(all(type(v) is int for v in result.values()))

    def test_malformed_booking_data(self):
        row = self.panel["large"]["sheets", 0, 0, 0]
        for weight, flags in ((1, []), (1, [True, False]), (1, [False]), (True, [True]),
                              (1.1, [True]), (0, [True]), (1, [1])):
            with self.assertRaises(ValueError):
                desks.summarize([(weight, row)], flags)

    def test_changed_rounds_index_and_content_are_rejected(self):
        with patch.object(desks.archive, "integrity", return_value={}):
            with self.assertRaises(ValueError):
                desks.load()
            with patch.object(desks, "read", return_value={}):
                with self.assertRaises(ValueError):
                    desks.load()
