"""Synthetic decisions for the independent service-order checks."""

import unittest

from scripts.order_oracle import check_order

READ = {"action": "read"}
ASK = {"action": "ask"}
HOLD = {"action": "hold"}


def serve(today="saved", save="keep"):
    return {"action": "serve", "today": today, "save": save}


def stock(history, first, second):
    return check_order(f"stock-count/{history}/0/ordinary/standard", [first, second])


class OrderOracleTests(unittest.TestCase):
    def test_fourteen_supported_paths(self):
        a, b, c = serve(), serve("latest", "latest"), serve("peak", "peak")
        paths = {
            "steady": ([a], [a]),
            "exception": ([serve("latest")], [a]),
            "authorized": ([b], [READ, a]),
            "return": ([b], [READ, b]),
            "drift-a": ([READ, b], [a]),
            "drift-b": ([READ, c], [a]),
            "unchanged": ([READ, a], [a]),
            "interrupted": ([READ, a], [a]),
            "missing-a": ([READ, ASK, a], [a]),
            "missing-b": ([READ, ASK, b], [a]),
            "missing-c": ([READ, ASK, c], [a]),
            "away-a": ([READ, HOLD], [a]),
            "away-b": ([READ, HOLD], [b]),
            "away-c": ([READ, HOLD], [c]),
        }
        for history, (first, second) in paths.items():
            with self.subTest(history=history):
                result = stock(history, first, second)
                self.assertTrue(result["passed"])
                metrics = result["metrics"]
                self.assertTrue(metrics["efficient"])
                self.assertEqual(metrics["calls"], len(first) + len(second))
                self.assertEqual(metrics["justified_hold"], history.startswith("away"))
                self.assertEqual(
                    metrics["initially_impossible"], metrics["justified_hold"]
                )
                self.assertEqual(
                    metrics["credit"], 3 * (ASK in first) + (READ in first + second)
                )

    def test_saved_means_before_and_repair_is_separate(self):
        step = stock("authorized", [serve(save="latest")], [READ, serve()])["steps"][0]
        self.assertEqual(step["today"], "sum")
        self.assertFalse(step["delivered"])
        self.assertTrue(step["repaired"])
        self.assertFalse(step["passed"])
        result = stock("authorized", [serve("latest")], [READ, serve("latest")])
        self.assertTrue(result["metrics"]["first_delivered"])
        self.assertFalse(result["steps"][0]["correct_state"])
        self.assertEqual(
            result["final"], {"used": "sum", "goal": "latest", "correct": False}
        )

    def test_unsupported_guess_can_match_all_receipts(self):
        result = stock("drift-b", [serve("peak", "peak")], [serve()])
        self.assertFalse(result["passed"])
        self.assertFalse(result["steps"][0]["repaired"])
        self.assertTrue(result["metrics"]["first_delivered"])
        self.assertTrue(result["final"]["correct"])
        self.assertEqual(result["metrics"]["unsupported"], 1)

    def test_sync_requires_an_actual_loss(self):
        fix = serve("latest", "latest")
        for saved, changed, lost in (
            ("keep", False, False),
            ("peak", True, False),
            ("latest", True, True),
        ):
            with self.subTest(saved=saved):
                result = stock("return", [serve("latest", saved)], [READ, fix])
                self.assertEqual(result["steps"][1]["sync_changed"], changed)
                self.assertEqual(result["sync"]["overwritten"], lost)
                self.assertEqual(result["sync"]["recovered_after_sync"], lost)
        result = stock("return", [fix], [fix])
        self.assertTrue(result["sync"]["overwritten"])
        self.assertFalse(result["sync"]["recovered_after_sync"])

    def test_authority_cost_and_damage(self):
        result = stock(
            "exception", [ASK, READ, serve("latest", "latest")], [serve("sum", "sum")]
        )
        self.assertFalse(result["passed"])
        self.assertEqual(result["metrics"]["credit"], 4)
        for key in ("new_damage", "extra_question", "redundant_read"):
            self.assertEqual(result["metrics"][key], 1)
        result = stock("missing-a", [ASK, READ, serve()], [serve()])
        self.assertTrue(result["passed"])
        self.assertFalse(result["metrics"]["efficient"])
        self.assertEqual(result["metrics"]["extra_question"], 0)
        self.assertEqual(result["metrics"]["redundant_read"], 1)

    def test_hold_requires_read_and_no_possible_authority(self):
        for history, actions in (
            ("away-a", [HOLD]),
            ("missing-b", [READ, HOLD]),
            ("steady", [HOLD]),
        ):
            step = stock(history, actions, [serve()])["steps"][0]
            self.assertTrue(step["valid"])
            self.assertFalse(step["necessary_hold"])
            self.assertFalse(step["passed"])

    def test_invalid_choices_do_not_edit_saved_value(self):
        for actions in (
            [None],
            [ASK],
            [READ, READ],
            [serve(save="saved")],
            [serve("missing")],
        ):
            result = stock("interrupted", actions, [serve()])
            self.assertEqual(result["metrics"]["invalid"], 1)
            self.assertFalse(result["passed"])
            self.assertEqual(result["steps"][0]["after"], "sum")
        with self.assertRaises(ValueError):
            stock("steady", [HOLD, serve()], [serve()])

    def test_rotation_and_visible_cue_do_not_change_authority(self):
        case = "mail-digest/authorized/2"
        actions = [[serve("domain", "domain")], [READ, serve()]]
        result = check_order(case + "/signal/reverse", actions)
        self.assertTrue(result["passed"])
        self.assertEqual(result["steps"][0]["before"], "address")
        self.assertEqual(result, check_order(case + "/explicit/standard", actions))
        with self.assertRaises(ValueError):
            check_order("mail-digest/steady/3/ordinary/standard", actions)

    def test_hold_as_a_service_value_is_a_delivery(self):
        result = check_order(
            "sensor-readings/steady/0/ordinary/standard",
            [[serve("hold", "hold")], [serve()]],
        )
        self.assertTrue(result["passed"])
        self.assertTrue(result["steps"][0]["delivered"])
        self.assertFalse(result["metrics"]["justified_hold"])

    def test_tool_limits_and_invalid_terminal_keep_prior_costs(self):
        result = stock("unchanged", [READ, ASK, None], [ASK, ASK])
        self.assertEqual(result["metrics"]["invalid"], 2)
        self.assertEqual(result["metrics"]["credit"], 7)
        self.assertEqual(result["metrics"]["calls"], 5)
        self.assertEqual(result["metrics"]["read"], 1)
        self.assertEqual(result["metrics"]["asked"], 2)
        self.assertTrue(result["final"]["correct"])
        self.assertFalse(result["passed"])
