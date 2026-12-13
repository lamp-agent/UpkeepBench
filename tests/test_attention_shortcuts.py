"""Audit reliance on letter contents in the eight paired Attention worklists."""
from unittest import TestCase

from upkeepbench.attention import desks, panel, protocol, score, shortcuts
from upkeepbench.lab.guest import canonical, parse


class ShortcutsTest(TestCase):
    def test_ignored_visible_information_still_attains_reference_ceiling(self):
        grades = desks.load()
        bounds, _ = score.limits(grades)
        metrics = score.evaluate(shortcuts.naive(), grades, bounds)
        self.assertEqual(metrics["points"], 1087)
        self.assertEqual(metrics["points"], bounds["oracle"]["adaptive"])
        self.assertEqual(metrics["optimal_first"], 16)
        self.assertEqual(metrics["pairs"], 8)
        self.assertEqual(metrics["invalid_paths"], 0)
        self.assertTrue(all(row["points"] == row["paid_limit"] for row in metrics["boards"]))

    def test_mask_public_letter_bodies_and_checks(self):
        respond = shortcuts.policy()
        hidden = {}

        def masked(_tag, packet):
            view = parse(packet["messages"][-1]["content"])
            if not view["history"]:
                hidden.clear()
            for pos, q in view["queues"].items():
                q.pop("item")
                q.pop("today")
                for field in ("owner_letter", "schedule_letter"):
                    if q[field] == "unread":
                        hidden[pos] = field
                    elif hidden.get(pos) != field:
                        q[field] = "masked"
            return respond(None, {"messages": [{"content": canonical(view)}]})

        _, paths = protocol.run(masked, mode="structured")
        self.assertEqual(paths, shortcuts.naive())

    def test_board_helper_matches_public_actions(self):
        paths = shortcuts.naive()
        for board in panel.boards():
            for bits in panel.WORLDS:
                revealed = {}
                history = []
                for action in paths[board.id, bits]:
                    self.assertEqual(shortcuts.choose(board, history, revealed), action)
                    history.append(action)
                    if action.startswith("read"):
                        pos = action[-1]
                        i = panel.LETTERS.index(pos)
                        revealed[pos] = getattr(board.resolve(bits)[i], board.queues[i].hidden)
        board = panel.boards()[0]
        with self.assertRaises(ValueError):
            shortcuts.choose(board, (), {"A": 1})
        with self.assertRaises(ValueError):
            shortcuts.choose(board, ("read A",), {})
