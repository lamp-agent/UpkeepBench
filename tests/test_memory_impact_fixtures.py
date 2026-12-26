"""Offline checks for the native compaction inputs and observation boundary."""

from collections import Counter
from copy import deepcopy
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.memory import reference, storage
from upkeepbench.memory.impact import fixtures


def retain(row, cursors):
    files = storage.disk(row["view"])
    original = files[storage.HISTORY].splitlines(keepends=True)
    files[storage.HISTORY] = "".join(original[i - 1] for i in cursors)
    return reference.predict("after", {"files": files, "ops": [], "limit": 0})


class ImpactFixturesTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(storage, "backend", side_effect=AssertionError("archive access")):
            cls.rows = fixtures.panel()
        cls.row = cls.rows["invoices-0000"]

    def test_common_starts_and_historical_windows(self):
        self.assertEqual(len(self.rows), 74)
        self.assertEqual(self.rows, fixtures.panel())
        counts = Counter()
        histories = set()
        for row in self.rows.values():
            case, view = row["case"], row["view"]
            control = row["kind"] == "control"
            self.assertEqual(storage.verify(view)["retained"], [1, 2, 3, 4, 5, 6])
            self.assertEqual(view["cursor"], 5 if control else 2)
            if not control:
                histories.add(tuple(view["pending"]))
                counts[case["id"], tuple(row["targets"])] += 1
                for member, target in zip(case["members"], row["targets"], strict=True):
                    message = member["updates"][member["options"].index(target)]
                    for text in (message, member["exception"]):
                        self.assertIn(member["name"] + ": " + text, view["pending"])
            for side in ("before", "after"):
                request = {"files": storage.disk(view), "ops": [{"compact": True}], "limit": 2}
                result = reference.predict(side, request)
                n = 1 if control else 2 if side == "before" else 4
                expected = {"problems": [], "pending": view["pending"][-n:]}
                self.assertEqual(fixtures.assess(row, result, result), expected)
        self.assertEqual(len(histories), 72)
        self.assertEqual(list(counts.values()), [4] * 18)

    def test_every_subset_of_unread_messages_is_scored_including_the_empty_set(self):
        for mask in product((False, True), repeat=4):
            result = retain(self.row, [i for i, keep in enumerate(mask, 3) if keep])
            actual = fixtures.assess(self.row, result, result)
            self.assertEqual(actual, {"problems": [], "pending": result["pending"]})

    def test_disabled_compaction_and_control_loss(self):
        view = self.row["view"]
        self.assertEqual(
            fixtures.assess(self.row, view, view),
            {"problems": ["redundant_processed"], "pending": view["pending"]},
        )
        for service in ("invoices", "reminders"):
            control = self.rows[service + "-control"]
            for cursors in ([6], [5], [4, 6], [4, 5, 6], [1, 2, 3, 4, 5, 6]):
                result = retain(control, cursors)
                actual = fixtures.assess(control, result, result)
                self.assertIn("control_window", actual["problems"])
                self.assertIsNone(actual["pending"])

    def test_extra_reordered_or_edited_records_cannot_supply_evidence(self):
        changed = retain(self.row, [3, 4, 5, 6])
        i = changed["paths"].index(storage.HISTORY)
        changed["bodies"][i] = changed["bodies"][i].replace("00:00", "00:01")
        forged = retain(self.row, [3, 4, 5, 6])
        forged["bodies"][i] = forged["bodies"][i].replace("Birch", "Cedar")
        forged["pending"] = [s.replace("Birch", "Cedar") for s in forged["pending"]]
        for view in (changed, forged, retain(self.row, [3, 5, 4, 6]), retain(self.row, [4, 4, 5, 6])):
            actual = fixtures.assess(self.row, view, view)
            self.assertEqual(actual, {"problems": ["history_changed"], "pending": None})

    def test_consistent_unauthorized_writes_still_invalidate_evidence(self):
        ops = [{"write_memory": "new note"}, {"write_user": "{}"}, {"cursor": 3}, {"compact": True}]
        files = storage.disk(self.row["view"])
        changed = reference.predict("after", {"files": files, "ops": ops, "limit": 2})
        actual = fixtures.assess(self.row, changed, changed)
        problems = ["cursor_changed", "memory_changed", "profile_changed"]
        self.assertEqual(actual, {"problems": problems, "pending": None})

    def test_side_effects_read_disagreement_and_restart(self):
        good = retain(self.row, [3, 4, 5, 6])
        for path, issue in (
            (storage.USER, "profile_changed"),
            (storage.MEM, "memory_changed"),
            (reference.LATEST, "cursor_changed"),
            (reference.PROCESSED, "cursor_changed"),
        ):
            changed = deepcopy(good)
            changed["bodies"][changed["paths"].index(path)] += " "
            actual = fixtures.assess(self.row, good, changed)
            self.assertEqual(
                actual["problems"], sorted([issue, "inconsistent_reads", "restart_changed"])
            )
            self.assertIsNone(actual["pending"])
        bad = dict(pending=[], retained=[], cursor=1, latest=1, user="bad", memory="bad")
        for key, value in bad.items():
            wrong = {**good, key: value}
            actual = fixtures.assess(self.row, wrong, wrong)
            self.assertEqual(actual, {"problems": ["inconsistent_reads"], "pending": None})
        lost = retain(self.row, [5, 6])
        actual = fixtures.assess(self.row, good, lost)
        self.assertEqual(actual, {"problems": ["restart_changed"], "pending": None})

    def test_unreadable_probe_is_inconclusive_in_either_phase(self):
        good = retain(self.row, [5, 6])
        invalid = deepcopy(good)
        invalid["bodies"][invalid["paths"].index(storage.HISTORY)] = "{"
        for bad in (
            None,
            [],
            {},
            invalid,
            {**good, "paths": []},
            {**good, "retained": [True]},
            {**good, "pending": "text"},
            {**good, "bodies": [None] * 5},
            {**good, "cursor": False},
        ):
            for initial, final in ((bad, good), (good, bad)):
                result = fixtures.assess(self.row, initial, final)
                self.assertEqual(result, {"problems": [fixtures.UNREADABLE], "pending": None})
