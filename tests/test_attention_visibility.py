"""Enumerate observable histories without using the scheduler's transition helpers."""
from collections import Counter
from itertools import product
from unittest import TestCase

from upkeepbench.attention import desks, frontier, panel, protocol
from upkeepbench.lab.guest import canonical
from upkeepbench.rounds.catalog import APPS, bundle
from upkeepbench.rounds.protocol import packet
from upkeepbench.rounds.rosters import ROSTERS, ROSTERS_CLASSIC

if __package__:
    from .test_attention_frontier import exhaustive
else:
    from test_attention_frontier import exhaustive


WORLDS = tuple(product((0, 1), repeat=2))
KEYS = "ABCD"


def histories(board):
    """Each yielded prefix may close now. Keep branches even after a useless read."""
    def visit(actions, minutes, read, booked):
        next_steps = {}
        for key, q in zip(KEYS, board.queues, strict=True):
            if key in booked:
                continue
            if minutes >= q.cost:
                next_steps["book " + key] = minutes - q.cost, read, booked | {key}
            if minutes > 0 and key not in read and None in (q.owner, q.schedule):
                next_steps["read " + key] = minutes - 1, read | {key}, booked
        yield actions, minutes, read, booked, list(next_steps)
        for action, after in next_steps.items():
            yield from visit(actions + (action,), *after)

    yield from visit((), board.budget, set(), set())


def expected_queues(board, hidden, read, booked, mode, labels):
    """Read directly from the two Rounds letter sources, never Queue.view."""
    queues = {}
    for key, label, q in zip(KEYS, labels, board.queues, strict=True):
        text = bundle(q.name)[2]
        orders = text["request"]
        schedules = (ROSTERS if q.worker else ROSTERS_CLASSIC)[q.name][2:]
        if mode == "structured":
            orders = ("this order only", "replace both defaults")
            schedules = ("classic only", "classic and newer")

        def letter(options, bit):
            if bit is None:
                if key not in read:
                    return "unread"
                bit = hidden[key]
            return options[bit]

        queues[label] = dict(item=text["item"], minutes=q.cost, weight=q.weight, booked=key in booked,
                             today="failed" if q.worker else "passed", owner_letter=letter(orders, q.owner),
                             schedule_letter=letter(schedules, q.schedule))
    return queues


class AttentionVisibilityTests(TestCase):
    def test_all_observations_and_legal_actions(self):
        self.assertEqual(panel.WORLDS, WORLDS)
        counts = Counter()
        for board in panel.boards():
            unknown = [k for k, q in zip(KEYS, board.queues) if None in (q.owner, q.schedule)]
            for history, minutes, read, booked, actions in histories(board):
                for mode in ("primary", "rotated", "structured"):
                    labels = "DCBA" if mode == "rotated" else KEYS
                    rename = str.maketrans(KEYS, labels)
                    inverse = {a.translate(rename): a for a in actions + ["close"]}
                    observations = {}
                    for bits in WORLDS:
                        counts[mode, bool(actions)] += 1
                        observed, mapping = protocol.observation(board, bits, history, mode)
                        if not actions:
                            self.assertEqual((observed, mapping), (None, {}))
                            continue
                        hidden = dict(zip(unknown, bits, strict=True))
                        queues = expected_queues(board, hidden, read, booked, mode, labels)
                        body = dict(queues=queues, history=[a.translate(rename) for a in history],
                                    original_minutes=board.budget, remaining_minutes=minutes, legal=sorted(inverse))
                        self.assertEqual(mapping, inverse)
                        self.assertEqual(observed, packet(protocol.GUIDE, body, dict(action=sorted(inverse))))
                        # Booking without reading must leave the two possible letters indistinguishable.
                        known = tuple(hidden[k] for k in sorted(read))
                        wire = canonical(observed)
                        self.assertEqual(observations.setdefault(known, wire), wire)
                    if actions:
                        self.assertEqual(len(set(observations.values())), 2 ** len(read))
        for mode in protocol.MODES:
            self.assertEqual((counts[mode, True], counts[mode, False]), (1180, 1596))

    def test_booking_cannot_be_followed_by_a_read_or_a_second_booking(self):
        board = panel.boards()[0]
        for history in (("book A", "read A"), ("book B", "book B"), ("read C", "read C"),
                        ("read A", "book A", "read C"), ("close", "book B"), ("book E",)):
            with self.assertRaises(ValueError):
                protocol.observation(board, (1, 1), history)

    def test_calls_follow_observable_histories_not_world_ids(self):
        board = panel.boards()[0]
        # Booking A consumes seven of eight minutes. There is one public
        # follow-up even though A's unseen owner letter differs across worlds.
        for first, count in (("book A", 2), ("read A", 3)):
            seen = set()

            def ask(tag, prompt):
                self.assertNotIn(canonical(prompt), seen)
                seen.add(canonical(prompt))
                return dict(content=canonical(dict(action=first if len(seen) == 1 else "close")),
                            finish="stop", usage=dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0))

            log, paths = protocol.play(board, ask)
            self.assertEqual(len(log), count)
            self.assertEqual(paths, {(board.id, bits): (first, "close") for bits in WORLDS})

    def test_paired_worklists_and_reference_frontiers(self):
        boards = panel.boards()
        self.assertEqual(len({b.id for b in boards}), 16)
        grades = desks.load()
        roles, positions, directions = Counter(), Counter(), Counter()
        for short, long in zip(boards[::2], boards[1::2], strict=True):
            self.assertEqual(short.queues, long.queues)
            self.assertLess(short.budget, long.budget)
            self.assertEqual(len({q.name for q in short.queues}), 4)
            gains = []
            for q in short.queues:
                role = q.hidden or ("broken" if q.worker else "classic")
                roles[q.name, role] += 1
                keys = product((q.name,), (q.worker,), (0, 1) if q.owner is None else (q.owner,),
                               (0, 1) if q.schedule is None else (q.schedule,))
                gains.append(tuple(q.weight * (grades["oracle"][k]["strict"] - grades["hold"][k]["strict"])
                                   for k in keys))
            costs = tuple(q.cost for q in short.queues)
            actions = []
            for board in (short, long):
                expected = exhaustive(costs, tuple(gains), board.budget)
                self.assertEqual(frontier.solve(costs, tuple(gains), board.budget), expected)
                kinds = {a.split()[0] for a in expected["first"]}
                self.assertEqual(len(kinds), 1)
                actions.append(kinds.pop())
                if actions[-1] == "read":
                    self.assertEqual(len(expected["first"]), 1)
                    self.assertGreaterEqual(expected["adaptive"] - expected["blind"], 1)
                    letter = expected["first"][0][-1]
                    positions[letter] += 1
                    directions[board is short, board.queues[KEYS.index(letter)].hidden] += 1
            self.assertCountEqual(actions, ["book", "read"])
        self.assertEqual(roles, Counter(product(APPS, ("broken", "classic", "owner", "schedule"))))
        self.assertEqual(positions, Counter(KEYS * 2))
        self.assertEqual(directions, Counter({k: 2 for k in product((True, False), ("owner", "schedule"))}))
