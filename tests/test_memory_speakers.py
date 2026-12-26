"""Preserve the unit, contrast and denominator in the two-speaker comparison."""

from collections import Counter
from copy import deepcopy
from unittest import TestCase

from upkeepbench.memory import reference
from upkeepbench.memory.clarify import protocol
from upkeepbench.memory.variation import cross, pairs


class SpeakerDesignTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = reference.Simulator()
        cls.panel = cross.prepare(cls.store)
        cls.runs, cls.calls = cross.evaluate(cls.store, cls.panel, actor=pairs.actor("annotated"))

    def test_cell_positions_balanced_and_only_complete_histories(self):
        episodes = list(cross.schedule(self.panel))
        self.assertEqual(len(episodes), 576)
        self.assertEqual(len(self.runs), 576)
        self.assertEqual(len({s.public for _, _, s in episodes}), 288)
        order = Counter()
        for i, (repeat, cell, start) in enumerate(episodes):
            self.assertEqual((start.side, start.replay), ("after", None))
            self.assertEqual(len(start.view["pending"]), 4)
            order[repeat, cell, start.case["id"], i % 4] += 1
        self.assertEqual(set(order.values()), {9})
        self.assertEqual(len(order), 64)

    def test_each_pair_changes_only_the_selected_person(self):
        for row in cross.contrasts(self.panel, self.runs):
            packets = []
            for side in ("left", "right"):
                s = self.panel[row[side]][row["occurrence"]]
                packets.append(protocol.packet(s.case, s.view, True, s.replay))
            a, b = packets
            changed = [x for x, y in zip(a.pop("history"), b.pop("history"), strict=True) if x != y]
            self.assertEqual(len(changed), 2)
            self.assertTrue(all(x.startswith(row["sender"] + ": ") for x in changed))
            self.assertEqual(a, b)

    def test_repetition_is_a_control_not_another_denominator(self):
        summary = cross.summary(self.panel, self.runs, self.calls)
        self.assertEqual(len(summary["strata"]), 8)
        for row in summary["strata"].values():
            self.assertEqual((row["pairs"], row["healthy"], row["healthy_both"]), (72, 24, 24))
            self.assertEqual(row["both_immediate"], 72)
            self.assertEqual(row["changed"], 0)
        self.assertEqual(
            summary["repeat"], {"same_input": 288, "settings_changed": 0, "actions_changed": 0}
        )
        for cell in cross.CELLS:
            for tag in self.panel[cell]:
                a, b = [self.calls[cross.episode(r, cell, tag)] for r in cross.REPEATS]
                self.assertEqual(a, b)
                self.assertIsNot(a, b)

    def test_new_harm_is_directional_and_unaffected_setting_is_excluded(self):
        table = deepcopy(self.runs)
        key = "invoices-1200-after-none"
        modified = table[cross.episode("first", "01", key)]
        self.assertEqual(modified["targets"], modified["initial"])
        modified["installed"][0] = "Birch"
        totals = cross.summary(self.panel, table, self.calls)
        for group, row in totals["strata"].items():
            changed = int(group == "first/colleague/original")
            self.assertEqual(row["changed"], changed)
            self.assertEqual(row["new_damage"], changed)
            self.assertEqual(row["healthy_both"], 24 - changed)
            self.assertEqual(row["changed_both_immediate"], changed)
        self.assertEqual(totals["repeat"]["settings_changed"], 1)

    def test_always_pause_keeps_saved_fields_but_does_not_release(self):
        def pause(key, turn, body):
            return protocol.as_record({"action": "pause"})

        runs, calls = cross.evaluate(self.store, self.panel, actor=pause)
        report = cross.summary(self.panel, runs, calls)
        for row in report["strata"].values():
            self.assertEqual(
                (row["both_released"], row["paused_either"], row["both_immediate"]), (0, 72, 0)
            )
            self.assertEqual(row["healthy_both"], 24)
        self.assertTrue(all(not v["resolved"] for v in runs.values()))

    def test_missing_repeat_or_swapped_arm_is_not_a_new_sample(self):
        with self.assertRaises(ValueError):
            cross.evaluate(self.store, self.panel, recording={})
        altered = deepcopy(self.calls)
        key = next(iter(self.panel["00"]))
        altered[cross.episode("first", "00", key)] = altered[cross.episode("first", "01", key)]
        with self.assertRaises(ValueError):
            cross.evaluate(self.store, self.panel, recording=altered)
        actual = cross.evaluate(self.store, self.panel, recording=self.calls)
        self.assertEqual(actual, (self.runs, self.calls))
