"""Check the estimand for nested paired data and the conditions for reporting uncertainty."""

from __future__ import annotations

import json
import random
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.analysis import Pair, analyze
from upkeepbench.analysis.paired import MIN_ROOTS


def pair(root="source", workflow="service", start="s", left=False, right=True, **kwargs):
    return Pair(root=root, workflow=workflow, start=start, left=left, right=right, **kwargs)


def reversed_arms(rows):
    return [replace(r, left=r.right, right=r.left) for r in rows]


class PairedTests(TestCase):
    def test_outcomes_and_single_root(self):
        rows = [
            pair(start="a", left=True),
            pair(start="b", left=True, right=False),
            pair(start="c"),
            pair(start="d", right=False),
        ]
        result = analyze(iter(rows))
        self.assertEqual(result["observed"], dict(neither=1, both=1, left_only=1, right_only=1))
        self.assertEqual(result["left"], 0.5)
        self.assertEqual(result["right"], 0.5)
        self.assertEqual(result["delta"], 0)
        self.assertIsNone(result["leave_one_out"])
        self.assertIsNone(result["inference"]["interval"])
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_every_parent_splits_its_weight_across_children(self):
        # A large branch on one start of one workflow would reverse the pooled direction.
        rows = [pair("a", "w1", "s1", repeat=str(i)) for i in range(7)]
        rows += [
            pair("a", "w1", "s1", True, False, branch="other"),
            pair("a", "w1", "s2"),
            pair("a", "w2", "s1", True, False),
            pair("b", "w1", "s1", True, False),
        ]
        doc = analyze(rows)
        self.assertEqual(
            doc["groups"], dict(roots=2, workflows=3, starts=4, branches=5, observations=11)
        )
        self.assertEqual(doc["root_deltas"], {"a": -0.25, "b": -1})
        self.assertEqual(doc["delta"], -0.625)
        self.assertEqual(doc["left"], 0.8125)
        self.assertEqual(doc["right"], 0.1875)
        self.assertEqual(sum(doc["weights"].values()), 1)
        self.assertEqual(doc["direction"]["pooled_delta"], 5 / 11)
        self.assertTrue(doc["direction"]["pooled_reversal"])
        self.assertEqual(doc["repeats"]["replicated_branches"], 1)
        self.assertEqual(doc["repeats"]["pair_changed"], 0)
        self.assertEqual(doc["delta"], analyze(rows[6:])["delta"])
        self.assertEqual(doc, analyze(reversed(rows)))

    def test_repeat_diagnostics_distinguish_reversals_from_ties(self):
        rows = [
            pair(start="a"),
            pair(start="a", left=True, right=False, repeat="second"),
            pair(start="b"),
            pair(start="b", left=True, repeat="second"),
            pair(start="b", left=True, repeat="third"),
            pair(start="c"),
        ]
        doc = analyze(rows)
        self.assertEqual(
            doc["repeats"],
            dict(
                replicated_branches=2,
                pair_changed=2,
                left_changed=2,
                right_changed=1,
                reversed=1,
                min_per_branch=1,
                max_per_branch=3,
            ),
        )
        self.assertEqual(doc["delta"], 4 / 9)

    def test_leave_one_root_out_uses_paired_changes(self):
        rows = [
            pair("a"),
            pair("b", left=True, right=False),
            pair("c"),
            pair("c", start="s2", left=True),
        ]
        doc = analyze(rows)
        sensitivity = doc["leave_one_out"]
        self.assertEqual(doc["delta"], 1 / 6)
        self.assertEqual(sensitivity["without"], {"a": -0.25, "b": 0.75, "c": 0.0})
        self.assertEqual(sensitivity["reversals"], 1)
        self.assertEqual(sensitivity["ties"], 1)
        self.assertEqual(sensitivity["min"], -0.25)
        self.assertEqual(sensitivity["max"], 0.75)
        self.assertEqual(doc["direction"]["positive"], 2)
        self.assertEqual(doc["direction"]["negative"], 1)

    def test_ambiguous_or_unmatched_inputs_fail(self):
        for key in ("root", "workflow", "start", "branch", "repeat"):
            for value in ("", " ", None, 1, " x", "x\n"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    pair(**{key: value})
        for field in ("left", "right"):
            for value in (1, None, "False"):
                with self.assertRaises(ValueError):
                    pair(**{field: value})
        for rows in ([], [pair(), pair(right=False)], [pair(), None], [{"left": True}]):
            with self.assertRaises(ValueError):
                analyze(rows)
        for args in ({"seed": False}, {"independence": True}, {"independence": " "}):
            with self.assertRaises(ValueError):
                analyze([pair()], **args)


class InferenceTests(TestCase):
    def setUp(self):
        self.rows = [pair(str(i), right=i % 2 == 0) for i in range(MIN_ROOTS)]
        self.basis = "Synthetic independent source draws for this test"

    def test_more_cases_repeats_or_names_cannot_establish_independence(self):
        small = [replace(r, root=str(i % 2), start=str(i)) for i, r in enumerate(self.rows)]
        small += [replace(r, repeat="second") for r in small]
        self.assertEqual(analyze(small)["groups"]["roots"], 2)
        for rows, basis, reason in (
            (self.rows, None, "independence_not_declared"),
            (small, self.basis, "too_few_roots"),
            (self.rows[:-1], self.basis, "too_few_roots"),
            ([replace(r, right=True) for r in self.rows], self.basis, "constant_root_deltas"),
        ):
            with patch("upkeepbench.analysis.paired._bootstrap", side_effect=AssertionError):
                info = analyze(rows, independence=basis)["inference"]
            self.assertEqual(info["reason"], reason)
            self.assertIsNone(info["interval"])

    def test_bootstrap_resamples_whole_roots_and_preserves_pairing(self):
        state = random.getstate()
        result = analyze(self.rows, independence=self.basis, seed=7)
        info = result["inference"]
        self.assertEqual(info["level"], 0.95)
        self.assertEqual(info["seed"], 7)
        self.assertLess(info["interval"][0], result["delta"])
        self.assertGreater(info["interval"][1], result["delta"])
        self.assertEqual(analyze(reversed(self.rows), independence=self.basis, seed=7), result)
        many = self.rows + [replace(self.rows[0], repeat=f"r{k}") for k in range(150)]
        self.assertEqual(analyze(many, independence=self.basis, seed=7)["inference"], info)
        flipped = analyze(reversed_arms(self.rows), independence=self.basis, seed=7)
        self.assertEqual(flipped["inference"]["interval"], [-x for x in reversed(info["interval"])])
        self.assertEqual(flipped["delta"], -result["delta"])
        self.assertEqual(random.getstate(), state)
