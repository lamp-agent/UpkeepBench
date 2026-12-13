"""Verify the shared-minute bounds against a literal hidden-world simulator."""
from itertools import product
from random import Random
from unittest import TestCase

from upkeepbench.attention.frontier import solve


def exhaustive(costs, gains, budget):
    # Keep concrete worlds, including the hidden outcomes of booked queues.
    # Traverse full action histories. Credit is computed only at termination.
    worlds = list(product(*(range(len(row)) for row in gains)))

    def histories(candidates, booked, read, minutes, allow_read):
        scores = {"close": sum(gains[i][w[i]] for w in candidates for i in booked)}
        for i, letter in enumerate("ABCD"):
            if i in booked:
                continue
            if minutes >= costs[i]:
                following = histories(candidates, booked + (i,), read, minutes - costs[i], allow_read)
                scores["book " + letter] = max(following.values())
            if allow_read and minutes and i not in read and len(gains[i]) == 2:
                total = 0
                for bit in (0, 1):
                    branch = [w for w in candidates if w[i] == bit]
                    following = histories(branch, booked, read + (i,), minutes - 1, allow_read)
                    total += max(following.values())
                scores["read " + letter] = total
        return scores

    def static(candidates):
        return max(histories(candidates, (), (), budget, False).values())

    actions = histories(worlds, (), (), budget, True)
    best = max(actions.values())
    return dict(adaptive=best / len(worlds), blind=static(worlds) / len(worlds),
                free=sum(static([world]) for world in worlds) / len(worlds),
                first=sorted(action for action in actions if actions[action] == best))


class AttentionFrontierTests(TestCase):
    def test_information_and_time_have_separate_value(self):
        # A single booking fits. With four minutes we can first read A,
        # taking 6 on success, otherwise switching to D for a guaranteed 3.
        costs = (3,) * 4
        gains = ((0, 6), (1, 5), (2, 4), (3,))
        self.assertEqual(solve(costs, gains, 4),
                         dict(blind=3, adaptive=4.5, free=5.125, first=["read A"]))
        # Another minute buys a second chance at 5 before resorting to D.
        self.assertEqual(solve(costs, gains, 5),
                         dict(blind=3, adaptive=5, free=5.125, first=["read A", "read B"]))

    def test_negative_gain_deferral_and_unobserved_booking(self):
        costs = (2,) * 4
        gains = ((-1, 1), (-3, 3), (-5, 5), (-7, 7))
        self.assertEqual(solve(costs, gains, 4),
                         dict(blind=0, adaptive=4.75, free=7.375, first=["read C", "read D"]))
        self.assertEqual(solve(costs, ((-1,),) * 4, 20),
                         dict(blind=0, adaptive=0, free=0, first=["close"]))
        # Booking two uncertain queues yields two unconditional expectations.
        # Reading would leave time for only one booking.
        self.assertEqual(solve(costs, ((0, 4),) * 4, 4),
                         dict(blind=4, adaptive=4, free=6.5, first=["book " + k for k in "ABCD"]))

    def test_ties_and_informationless_letters(self):
        gains = ((1, 1), (0, 0), (-1,), (-2,))
        costs = (3,) * 4
        self.assertEqual(solve(costs, gains, 0),
                         dict(blind=0, adaptive=0, free=0, first=["close"]))
        self.assertEqual(solve(costs, gains, 1),
                         dict(blind=0, adaptive=0, free=0, first=["close", "read A", "read B"]))
        self.assertEqual(solve(costs, gains, 4),
                         dict(blind=1, adaptive=1, free=1, first=["book A", "read A", "read B"]))
        self.assertEqual(solve((4, 3, 5, 6), ((0, 6), (2,), (4,), (1,)), 5),
                         dict(blind=4, adaptive=4, free=5, first=["book C", "read A"]))

    def test_cross_check_against_action_histories(self):
        rng = Random(910)
        for sizes in product((1, 2), repeat=4):
            costs = tuple(rng.randint(2, 7) for _ in sizes)
            gains = tuple(tuple(rng.randint(-3, 7) for _ in range(n)) for n in sizes)
            previous = 0
            for budget in range(9):
                with self.subTest(costs=costs, gains=gains, budget=budget):
                    answer = solve(costs, gains, budget)
                    self.assertEqual(answer, exhaustive(costs, gains, budget))
                    self.assertLessEqual(answer["blind"], answer["adaptive"])
                    self.assertLessEqual(answer["adaptive"], answer["free"])
                    self.assertLessEqual(previous, answer["adaptive"])
                    previous = answer["adaptive"]
            unlimited = solve(costs, gains, sum(costs) + sizes.count(2))
            self.assertEqual(unlimited["adaptive"], unlimited["free"])

    def test_reject_malformed_inputs(self):
        costs, gains = (2, 3, 4, 7), ((1,), (2, 3), (4,), (5,))
        for bad in (None, (2,), (1, 2, 3, 4), (8, 2, 3, 4), (True, 3, 4, 5), (2.0,) * 4):
            with self.assertRaises(ValueError):
                solve(bad, gains, 5)
        for bad in (None, ((0,),), (None,) * 4, ((),) * 4, ((1, 2, 3),) * 4,
                    ((1, False),) * 4, ((4.0,),) * 4):
            with self.assertRaises(ValueError):
                solve(costs, bad, 5)
        for bad in (-1, 3.5, False, None):
            with self.assertRaises(ValueError):
                solve(costs, gains, bad)
