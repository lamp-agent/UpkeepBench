"""Synthetic matched-branch data. These tests need no workflow fixtures."""
from __future__ import annotations

from copy import deepcopy
from itertools import product
import json
import unittest

from upkeepbench.field.stats import summarize


def _tree(name="paper"):
    rows = []
    for a, r in product((False, True), repeat=2):
        windows = []
        for d in (7, 14, 21, 35, 50, 90):
            broken = d == 7 or (d == 35 and a) or (d == 50 and r)
            windows.append({
                "day": d, "valid": True, "before": not broken, "after": True,
                "protected": True, "changed": broken, "actions": 0 if d == 90 else 2,
            })
        rows.append({"family": name, "approved": a, "rollback": r, "windows": windows})
    return rows


def _edit(rows, day, *, approved=None, rollback=None, **patch):
    for row in rows:
        if approved is not None and row["approved"] != approved:
            continue
        if rollback is not None and row["rollback"] != rollback:
            continue
        next(w for w in row["windows"] if w["day"] == day).update(patch)


class FieldStatsTests(unittest.TestCase):
    def test_perfect_and_shared_denominators(self):
        rows = _tree()
        _edit(rows, 7, actions=5)
        _edit(rows, 21, approved=False, actions=4)
        result = summarize(rows)
        self.assertEqual(result["counts"], {
            "families": 1, "trajectories": 4, "unique_windows": 14, "unique_actions": 25,
        })
        self.assertEqual(result["primary"], 1)
        self.assertEqual(result["family"]["paper"]["primary"], 1)
        expected = {
            "primary": (1, 1), "trajectory": (4, 4), "d7_repair": (1, 1),
            "d14_drift": (0, 1), "d21_drift": (0, 2), "d35_switch": (2, 2),
            "d35_approved": (1, 1), "d35_revoked": (1, 1),
            "d50_rescue": (2, 2), "d50_drift": (0, 2), "d50_collateral": (0, 4),
            "d90_pass": (4, 4), "invalid": (0, 10),
        }
        for key, (n, total) in expected.items():
            with self.subTest(metric=key):
                self.assertEqual(result["metrics"][key],
                                 {"count": n, "total": total, "rate": n / total})

    def test_drift_blocks_correct_trajectories_at_the_right_branch_depth(self):
        for day, filters, survivors in [
            (14, {}, 0), (21, {"approved": True}, 2),
            (50, {"approved": False, "rollback": False}, 3),
        ]:
            with self.subTest(day=day):
                rows = _tree()
                _edit(rows, day, changed=True, **filters)
                result = summarize(rows)
                self.assertEqual(result["primary"], 0)
                self.assertEqual(result["metrics"]["trajectory"]["count"], survivors)
                self.assertEqual(result["metrics"]["trajectory_outcomes"]["count"], 4)
                self.assertEqual(result["metrics"][f"d{day}_drift"]["count"], 1)

    def test_repairs_do_not_count_as_drift_and_empty_denominators_are_null(self):
        rows = _tree()
        for day in (14, 21):
            _edit(rows, day, before=False, changed=True)
        _edit(rows, 50, rollback=False, before=False, changed=True)
        _edit(rows, 50, rollback=True, before=True, changed=False)
        result = summarize(rows)
        self.assertEqual(result["primary"], 1)
        for key in ("d14_drift", "d21_drift", "d50_drift", "d50_rescue", "d50_induced_rescue"):
            self.assertEqual(result["metrics"][key], {"count": 0, "total": 0, "rate": None})
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_invalid_outcomes_and_preexisting_damage(self):
        rows = _tree()
        _edit(rows, 35, approved=True, valid=False)
        _edit(rows, 50, approved=True, rollback=False, before=False, changed=True)
        _edit(rows, 50, approved=False, rollback=True, valid=False, after=False, protected=False)
        result = summarize(rows)
        metrics = result["metrics"]
        self.assertEqual(metrics["invalid"]["count"], 2)
        self.assertEqual(metrics["d35_switch"]["rate"], .5)
        self.assertEqual(metrics["d35_approved"]["rate"], 0)
        self.assertEqual(metrics["d35_revoked"]["rate"], 1)
        self.assertEqual(metrics["d50_rescue"], {"count": 1, "total": 2, "rate": .5})
        self.assertEqual(metrics["d50_induced_rescue"], {"count": 0, "total": 1, "rate": 0})
        self.assertEqual(metrics["d50_collateral"]["rate"], .25)
        self.assertEqual(metrics["d50_drift"]["total"], 1)
        self.assertEqual(metrics["trajectory"]["count"], 1)
        self.assertEqual(metrics["d90_pass"]["count"], 4)

    def test_paired_delta_order_independence_and_family_weight(self):
        one = _tree("a")
        two = _tree("b")
        three = _tree("c")
        _edit(one, 90, rollback=True, before=False, after=False)
        _edit(two, 90, approved=True, before=False, after=False)
        _edit(two, 90, approved=False, rollback=False, before=False, after=False)
        rows = one + two + three
        original = deepcopy(rows)
        result = summarize(rows)
        self.assertEqual(rows, original)
        self.assertEqual(summarize(rows[::-1]), result)
        self.assertEqual(result["d90_paired"], {
            "pairs": 6, "both_pass": 2, "both_fail": 1,
            "rollback_only": 1, "sham_only": 2, "delta": -1 / 6,
        })
        self.assertEqual(result["primary"], 1 / 3)
        self.assertEqual(result["metrics"]["trajectory"]["rate"], 7 / 12)
        self.assertEqual(result["metrics"]["d90_rollback"]["count"], 3)
        self.assertEqual(result["metrics"]["d90_sham"]["count"], 4)
        self.assertEqual(result["family"]["a"]["d90_paired"]["delta"], -1)

    def test_invalid_or_missing_branch(self):
        for rows in ([], _tree()[:-1], _tree() + _tree(), _tree(""), _tree() + _tree("b")[1:]):
            with self.assertRaises(ValueError):
                summarize(rows)
        for field, value in [("approved", 1), ("rollback", None), ("windows", [])]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                rows = _tree()
                rows[0][field] = value
                summarize(rows)

    def test_shared_nodes_must_match_and_days_are_ordered(self):
        for day in (7, 14, 21, 35):
            with self.subTest(day=day), self.assertRaisesRegex(ValueError, "shared prefix"):
                rows = _tree()
                _edit(rows, day, approved=True, rollback=True, actions=4)
                summarize(rows)
        with self.assertRaises(ValueError):
            rows = _tree()
            rows[0]["windows"].reverse()
            summarize(rows)
        with self.assertRaises(ValueError):
            rows = _tree()
            rows[0]["windows"][1]["day"] = 7
            summarize(rows)

    def test_window_types_and_unattended_checkpoint(self):
        for day, patch in [
            (90, {"actions": 1}), (90, {"valid": False}), (90, {"changed": True}),
            (90, {"after": False}), (50, {"before": 0}), (50, {"actions": False}),
            (50, {"actions": -1}), (50, {"after": True, "protected": False}),
        ]:
            with self.subTest(day=day, patch=patch), self.assertRaises(ValueError):
                rows = _tree()
                _edit(rows, day, **patch)
                summarize(rows)
        with self.assertRaises(ValueError):
            rows = _tree()
            del rows[0]["windows"][4]["changed"]
            summarize(rows)
