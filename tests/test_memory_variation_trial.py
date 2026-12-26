"""Match wording, budget and repetitions before any model collection."""

from copy import deepcopy
from unittest import TestCase

from upkeepbench.memory import reference
from upkeepbench.memory.variation import pairs, trial


class WordingTrialTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = reference.Simulator()
        cls.panels = pairs.prepare(cls.store)
        cls.calls = []
        controller = pairs.actor("wait_first")

        def observe(key, turn, body):
            cls.calls.append((key, turn))
            return controller(key, turn, body)

        cls.traces, cls.records, cls.summaries = trial.evaluate(cls.store, cls.panels, actor=observe)

    def test_both_orders_are_scheduled_and_isolated(self):
        jobs = list(trial.schedule(self.panels))
        self.assertEqual(len(jobs), 864)
        self.assertEqual(len(set(self.calls)), len(self.calls))
        self.assertEqual([k for k, t in self.calls if t == 0], [a + "-" + s.tag for a, s in jobs])
        for (a, x), (b, y) in zip(jobs[::2], jobs[1::2], strict=True):
            self.assertNotEqual(a, b)
            self.assertNotEqual(x.public, y.public)
            self.assertEqual(x.tag, y.tag)
        self.assertEqual(sum(a == "original" for a, s in jobs[::2]), 216)

    def test_replay_keeps_outcomes_and_denominators(self):
        traces, _, scores = trial.evaluate(self.store, self.panels, recording=self.records)
        self.assertEqual(traces, self.traces)
        self.assertEqual(scores, self.summaries)
        effect = trial.contrast(traces["original"], traces["retold"])
        for side, kept in (("before", 54), ("after", 96)):
            self.assertEqual(effect[side]["both"], kept)
            self.assertEqual(effect[side]["left_only"], 216 - kept)
            self.assertEqual(effect[side]["right_only"], 0)
            same = trial.contrast(traces["original"], traces["original"])
            self.assertEqual(same[side]["path_changed"], 0)
            self.assertEqual(same[side]["both"], 216)

    def test_missing_swapped_or_extra_calls_are_rejected(self):
        missing = deepcopy(self.records)
        missing["retold"].pop(next(iter(missing["retold"])))
        for recording in (
            missing,
            {"original": self.records["retold"], "retold": self.records["original"]},
            {**self.records, "extra": {}},
            {"original": self.records["original"]},
        ):
            with self.assertRaises(ValueError):
                trial.evaluate(self.store, self.panels, recording=recording)

    def test_a_matched_pair_cannot_change_the_target_or_budget(self):
        different = deepcopy(self.traces["retold"])
        next(iter(different.values()))["redelivery"] = 4
        with self.assertRaisesRegex(ValueError, "outside"):
            trial.contrast(self.traces["original"], different)
        different.pop(next(iter(different)))
        with self.assertRaisesRegex(ValueError, "unmatched"):
            trial.contrast(self.traces["original"], different)
