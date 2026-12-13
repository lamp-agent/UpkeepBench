"""Inference contracts use synthetic results, independent of any lab runner."""
from __future__ import annotations

from copy import deepcopy
from itertools import product
import json
import random
import unittest

from upkeepbench.lab.spec import VARIANTS
from upkeepbench.lab.stats import compare, summarize


def panel(wins=(4,), seeds=(0,)):
    """Set each family's number of durable fault successes on every seed."""
    rows = []
    for i, total in enumerate(wins):
        for seed in seeds:
            for j, variant in enumerate(VARIANTS):
                fault = variant not in ("healthy", "transient")
                success = not fault or j < total
                rows.append({
                    "id": f"{i}-{seed}-{variant}", "seed": seed,
                    "family": f"f{i}", "variant": variant,
                    "ok": True, "replay": True, "future": True, "protected": True,
                    "recurrence": success, "passed": success, "changed": fault,
                    "steps": 2, "edits": int(fault), "previews": 1,
                })
    return rows


class LabStatsTests(unittest.TestCase):
    def test_single_workflow_denominators_and_harms(self):
        rows = panel(seeds=(1, 2))
        rows[0].update(ok=False, passed=False)
        rows[1].update(protected=False, passed=False)
        rows[4].update(changed=True, edits=1, ok=False, passed=False)
        rows[5].update(changed=True, edits=1, passed=False)
        report = summarize(rows)
        self.assertEqual(report["denominators"], {
            "families": 1, "seeds": 2, "panels": 2, "per_variant": 2,
            "episodes": 12, "faults": 8, "controls": 4,
        })
        m = report["macro"]
        self.assertEqual(m["durable"], 6 / 8)
        self.assertEqual(m["replay"], 7 / 8)
        self.assertEqual(m["control_drift"], 2 / 4)
        self.assertEqual(m["regression"], 1 / 12)
        self.assertEqual(m["joint"], 8 / 12)
        self.assertEqual(m["all6"], .5)
        self.assertEqual(m["ok_rate"], 10 / 12)
        self.assertEqual(m["edits"], 10 / 12)
        self.assertEqual(report["family"]["f0"], m)
        self.assertEqual(report["variant"]["memory"]["joint"], .5)
        self.assertEqual(report["ci95"]["durable"], [.75, .75])
        self.assertTrue(report["inference"]["warning"])
        self.assertEqual(compare(rows, panel(seeds=(1, 2)))["p_value"], 1)

    def test_bootstrap_groups_repeated_seeds_and_is_order_invariant(self):
        original = panel((4, 2, 0))
        repeated = panel((4, 2, 0), (9, 12, 44))
        before = deepcopy(repeated)
        rng_state = random.getstate()
        report = summarize(repeated)
        self.assertEqual(repeated, before)
        self.assertEqual(report, summarize(repeated[::-1]))
        self.assertEqual(random.getstate(), rng_state)
        self.assertEqual(report["ci95"], summarize(original)["ci95"])
        self.assertEqual(report["ci95"]["durable"], [0, 1])
        self.assertEqual(report["macro"]["durable"], .5)
        self.assertEqual(report["macro"]["recurrence"], .5)
        self.assertEqual(report["macro"]["all6"], 1 / 3)
        self.assertEqual(report["macro"]["future"], 1)
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)

    def test_constant_paired_effect_and_duplicate_seed_precision(self):
        left, right = (4, 1, 2, 3, 1, 4), (3, 0, 1, 2, 0, 3)
        result = compare(panel(left), panel(right)[::-1])
        self.assertEqual(result["p_value"], 2 / 64)
        self.assertEqual(result["delta"]["durable"], .25)
        self.assertEqual(result["ci95"]["durable"], [.25, .25])
        self.assertEqual(compare(panel(right), panel(left))["delta"]["durable"], -.25)
        repeated = compare(panel(left, (1, 2, 3)), panel(right, (1, 2, 3)))
        self.assertEqual(repeated["p_value"], result["p_value"])
        self.assertEqual(repeated["ci95"]["durable"], result["ci95"]["durable"])

    def test_exact_test_matches_enumeration_with_signs_zeros_and_ties(self):
        left, right = (4, 2, 2, 1, 0), (0, 0, 2, 2, 1)
        diffs = [a - b for a, b in zip(left, right)]
        extreme = 0
        for signs in product((-1, 1), repeat=len(diffs)):
            if abs(sum(d * s for d, s in zip(diffs, signs))) >= abs(sum(diffs)):
                extreme += 1
        result = compare(panel(left), panel(right))
        self.assertEqual(result["p_value"], extreme / 2 ** len(diffs))
        self.assertEqual(result["inference"]["nonzero_families"], 4)
        self.assertEqual(compare(panel(left), panel(left))["p_value"], 1)

    def test_rejects_partial_panels_duplicates_and_invalid_types(self):
        partial = panel((4, 3), seeds=(1, 2))[:-6]
        for rows in ([], panel()[:-1], panel() + panel(), partial):
            with self.assertRaises(ValueError):
                summarize(rows)
        for field, wrong in [
            ("id", ""), ("id", panel()[1]["id"]), ("variant", VARIANTS[1]),
            ("variant", "other"), ("seed", False), ("family", None), ("ok", 1),
            ("passed", False), ("future", "yes"), ("steps", 1.5), ("edits", -1),
            ("previews", True), ("replay", False), ("recurrence", False),
            ("steps", 0), ("steps", 17), ("previews", 3), ("edits", 0), ("edits", 4),
        ]:
            with self.subTest(field=field, value=wrong), self.assertRaises(ValueError):
                rows = panel()
                rows[0][field] = wrong
                summarize(rows)
        with self.assertRaises(ValueError):
            rows = panel()
            del rows[0]["changed"]
            summarize(rows)
        with self.assertRaises(ValueError):
            rows = panel()
            rows[4].update(changed=True, edits=1)
            summarize(rows)

    def test_pairing_rejects_different_ids_and_swapped_labels(self):
        changed = panel()
        changed[0]["id"] += "_other"
        swapped = panel()
        swapped[0]["id"], swapped[1]["id"] = swapped[1]["id"], swapped[0]["id"]
        for rows in (changed, swapped):
            with self.assertRaisesRegex(ValueError, "mismatch"):
                compare(rows, panel())
