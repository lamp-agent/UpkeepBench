"""Offline checks of the clarification tree against small, closed-form cases."""

import unittest
from itertools import product

from upkeepbench.memory.clarify.bounds import solve


class ClarifyBoundsTests(unittest.TestCase):
    def test_only_one_joint_default_is_safe_to_release(self):
        self.assertEqual(
            solve([("A", "X")] * 3, replay=0),
            {
                "guaranteed": True,
                "min_questions": 0,
                "min_waits": 0,
                "optimal_first": ["release"],
                "best_correct": 3,
            },
        )

    def test_both_orders_are_optimal_when_both_people_are_unknown(self):
        worlds = list(product("ABC", "XYZ"))
        for role in (0, 1):
            result = solve(worlds, replay=role)
            self.assertEqual(result["optimal_first"], [f"ask_{1 - role}", "wait"])
            self.assertEqual((result["min_questions"], result["min_waits"]), (1, 1))
            self.assertEqual(result["best_correct"], 9)
            for partial in (solve(worlds), solve(worlds, replay=role, questions=0)):
                self.assertFalse(partial["guaranteed"])
                self.assertIsNone(partial["min_questions"])
                self.assertIsNone(partial["min_waits"])
                self.assertEqual(partial["optimal_first"], ["pause"])
                self.assertEqual(partial["best_correct"], 3)

    def test_correlation_can_make_one_answer_sufficient(self):
        pairs = [("A", "Z"), ("B", "X"), ("C", "Y")]
        self.assertEqual(solve(pairs)["optimal_first"], ["ask_0", "ask_1"])
        for role in (0, 1):
            result = solve(pairs, replay=role)
            self.assertEqual(result["optimal_first"], ["wait"])
            self.assertEqual((result["min_questions"], result["min_waits"]), (0, 1))
        # Waiting would still require asking in one branch. Asking first saves a round.
        pairs[1] = ("A", "X")
        self.assertEqual(solve(pairs, replay=0)["optimal_first"], ["ask_1"])

    def test_weights_apply_to_joint_guesses_only(self):
        worlds = [("A", "Y")] * 4 + [("B", "X")] * 4 + [("A", "X")]
        self.assertEqual(solve(worlds, questions=0)["best_correct"], 4)
        self.assertEqual(solve(worlds)["best_correct"], 8)
        self.assertFalse(solve(worlds)["guaranteed"])
        self.assertEqual(solve(worlds, replay=0)["best_correct"], 9)
        self.assertEqual(solve(worlds), solve(worlds[::-1]))
        worlds.extend([("C", "Y")] * 5)
        self.assertEqual(solve(worlds)["best_correct"], 13)
        self.assertEqual(solve(worlds, questions=0, replay=1)["best_correct"], 9)

    def test_every_nonempty_subset_of_three_by_three(self):
        # On distinct pairs, a single observation correctly identifies at most
        # one pair per distinct answer. Seeing both coordinates removes all ties.
        grid = list(product("ABC", "XYZ"))
        for mask in range(1, 1 << len(grid)):
            rows = [pair for i, pair in enumerate(grid) if mask & (1 << i)]
            n = len(rows)
            sizes = [len(set(column)) for column in zip(*rows)]
            self.assertEqual(solve(rows, questions=0)["best_correct"], 1)
            single = solve(rows)
            self.assertEqual(single["best_correct"], max(sizes))
            self.assertEqual(single["guaranteed"], max(sizes) == n)
            unique = [f"ask_{i}" for i, size in enumerate(sizes) if size == n]
            self.assertEqual(single["optimal_first"], ["release"] if n == 1 else unique or ["pause"])
            for role, size in enumerate(sizes):
                passive = solve(rows, replay=role, questions=0)
                self.assertEqual(passive["best_correct"], size)
                self.assertEqual(passive["guaranteed"], size == n)
                move = "release" if n == 1 else "wait" if size == n else "pause"
                self.assertEqual(passive["optimal_first"], [move])
                full = solve(rows, replay=role)
                self.assertTrue(full["guaranteed"])
                self.assertEqual(full["best_correct"], n)
                if size == n:
                    moves, cost = [move], (0, int(n > 1))
                elif unique:
                    moves, cost = unique, (1, 0)
                else:
                    moves, cost = [f"ask_{1 - role}", "wait"], (1, 1)
                self.assertEqual(full["optimal_first"], moves)
                self.assertEqual((full["min_questions"], full["min_waits"]), cost)

    def test_rejects_bad_worlds_and_budgets(self):
        malformed = (
            None,
            [],
            (("A", "B"),),
            ["AB"],
            [["A", "B"]],
            [("A",)],
            [("A", "", "B")],
        )
        for worlds in (*malformed, [("A", " ")], [("A", 1)], [("A", "X"), None]):
            with self.subTest(worlds=worlds), self.assertRaises(ValueError):
                solve(worlds)
        for key in ("questions", "replay"):
            for value in (True, False, 0.0, 1.0, -1, 2, "0"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    solve([("A", "X")], **{key: value})
        with self.assertRaises(ValueError):
            solve([("A", "X")], questions=None)
