"""Independent checks from individual cases, without any retained evaluation records."""

from collections import Counter
from fractions import Fraction
from itertools import product
from unittest import TestCase

from upkeepbench.blind.attainable import Grid
from upkeepbench.blind.protocol import BRANCHES, BUDGET, PPM


def panel(groups):
    grid = Grid(sorted(Counter(groups).items()))
    weights = [Fraction(1, len(groups) * size) for size in groups for _ in range(size)]
    return grid, weights


def check(grid, scale, rates, bad=0, branches=0, calls=0, tokens=0):
    costs = {"calls": calls, "tokens": tokens, "elapsed_ms": 0}
    grid.check_joint(rates, scale, costs, BUDGET, bad, branches, len(BRANCHES))


def overrun(rate):
    return {
        "first": PPM,
        "followup": PPM,
        "controls": PPM,
        "complete": PPM - rate,
        "peer_harm": 0,
        "over_budget": rate,
    }


class JointFeasibility(TestCase):
    def test_every_three_way_intersection_against_individual_case_assignments(self):
        for groups, scale in (((1, 2), 4), ((1, 2), 2), ((1, 1, 2), 6)):
            grid, weights = panel(groups)
            masks = range(1 << len(weights))
            rates = [
                round(scale * sum(w for i, w in enumerate(weights) if mask & (1 << i)))
                for mask in masks
            ]
            reachable = {
                (rates[a], rates[b], rates[c], rates[a & b & c])
                for a, b, c in product(masks, repeat=3)
            }
            for row in product(range(scale + 1), repeat=4):
                first, later, normal, all_three = row
                values = {
                    "first": first,
                    "followup": later,
                    "controls": normal,
                    "complete": all_three,
                    "peer_harm": 0,
                    "over_budget": 0,
                }
                try:
                    check(grid, scale, values)
                    accepted = True
                except ValueError:
                    accepted = False
                self.assertEqual(accepted, row in reachable, (groups, scale, row))

    def test_minimum_call_spend_for_each_observable_overrun_pattern(self):
        for groups in ((1, 2), (1, 1, 2), (2, 3), (1, 2, 3)):
            grid, weights = panel(groups)
            minimum = {}
            for per_case in product(range(4), repeat=len(weights)):
                bad = sum(n > 0 for n in per_case)
                branches = sum(per_case)
                rate = round(PPM * sum(w for w, n in zip(weights, per_case) if n))
                # The cheapest calls-only overrun consumes six calls on each affected branch.
                spend = round(6000 * sum(w * n for w, n in zip(weights, per_case)))
                key = bad, branches, rate
                minimum[key] = min(minimum.get(key, spend), spend)
            for (bad, branches, rate), amount in minimum.items():
                check(grid, PPM, overrun(rate), bad, branches, calls=amount)
                if amount:
                    with self.assertRaises(ValueError):
                        check(grid, PPM, overrun(rate), bad, branches, calls=amount - 1)

    def test_unequal_branch_weights_cannot_pool_partial_meter_budgets(self):
        # One branch of weight 3/12 and one of weight 2/12 must each fit a
        # meter. Capacities of 4/12 and 1/12 add up but cannot fit both.
        grid, _ = panel((2, 3))
        rates = overrun(416667)
        with self.assertRaises(ValueError):
            check(grid, PPM, rates, 2, 2, calls=2000, tokens=682750)
        check(grid, PPM, rates, 2, 2, calls=2500, tokens=682750)

    def test_exact_rounding_endpoints_and_large_histogram_fallback(self):
        # One affected member of the eight-case group, costing 8193 tokens at weight 1/16.
        grid, _ = panel((1, 8))
        rates = overrun(62500)
        check(grid, PPM, rates, 1, 1, tokens=512062)
        with self.assertRaises(ValueError):
            check(grid, PPM, rates, 1, 1, tokens=512061)
        # Three branches of one singleton. The weighted mean is just below 4 milli-calls.
        grid = Grid([[1, 5000], [2, 1]])
        rate = round(Fraction(PPM, 5001))
        check(grid, PPM, overrun(rate), 1, 3, calls=4)
        with self.assertRaises(ValueError):
            check(grid, PPM, overrun(rate), 1, 3, calls=3)
