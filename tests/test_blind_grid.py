"""Compare the public arithmetic checks with explicit small anonymous group assignments."""

from fractions import Fraction
from itertools import product
from unittest import TestCase

from upkeepbench.blind.attainable import Grid, interval


class PublicGrid(TestCase):
    def test_ties_round_to_even_and_include_the_correct_endpoints(self):
        self.assertEqual(interval(0, 8, 4), (0, 1))
        self.assertEqual(interval(1, 8, 4), (2, 2))
        self.assertEqual(interval(2, 8, 4), (3, 5))

    def test_every_rate_and_bad_case_count_against_explicit_assignments(self):
        profiles = [
            [[1, 1]],
            [[1, 1], [2, 1]],
            [[2, 1], [3, 1]],
            [[1, 2], [3, 2], [4, 1]],
            [[2, 1], [3, 1], [4, 1], [5, 1]],
        ]
        for profile in profiles:
            grid = Grid(profile)
            sizes = [s for s, number in profile for _ in range(number)]
            outcomes = {
                (sum(row), sum(Fraction(n, s) for n, s in zip(row, sizes)) / len(sizes))
                for row in product(*(range(s + 1) for s in sizes))
            }
            for scale in (4, 17, 37):
                allowed = {(k, round(rate * scale)) for k, rate in outcomes}
                allowed.update((None, round(rate * scale)) for _, rate in outcomes)
                for count in (None, *range(sum(sizes) + 1)):
                    for rate in range(scale + 1):
                        try:
                            grid.check(rate, scale, count=count)
                            accepted = True
                        except ValueError:
                            accepted = False
                        self.assertEqual(
                            accepted, (count, rate) in allowed, (profile, count, rate, scale)
                        )

    def test_cost_meters_allow_integer_sums_and_nontrivial_rounded_values(self):
        for profile in ([[1, 1]], [[2, 1], [3, 1]], [[3, 1], [4, 1], [5, 1]]):
            grid = Grid(profile)
            sizes = [s for s, number in profile for _ in range(number)]
            values = {Fraction(0)}
            for s in sizes:
                values = {v + Fraction(c, s) for v in values for c in range(3 * s + 1)}
            for scale in (7, 1000):
                allowed = {round(v * scale / len(sizes)) for v in values}
                for amount in range(3 * scale + 1):
                    try:
                        grid.check(amount, scale, cap=3)
                        accepted = True
                    except ValueError:
                        accepted = False
                    self.assertEqual(accepted, amount in allowed, (profile, amount, scale))
