"""Check the letter intervention independently of the original allocation results."""
from collections import Counter
from copy import deepcopy
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.attention import desks, frontier, protocol, shortcuts, study, twins
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import parse
from upkeepbench.rounds.protocol import packet
from upkeepbench.watch.study import read

if __package__:
    from .test_attention_frontier import exhaustive
else:
    from test_attention_frontier import exhaustive


def payoffs(board, grades):
    """Use the actual strict outcomes from the two frozen Rounds controls."""
    for q in board.queues:
        owner = (0, 1) if q.owner is None else (q.owner,)
        schedule = (0, 1) if q.schedule is None else (q.schedule,)
        keys = product((q.name,), (q.worker,), owner, schedule)
        yield tuple(q.weight * (grades["oracle"][k]["strict"] - grades["hold"][k]["strict"])
                    for k in keys)


class AttentionTwinTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blocks = tuple(twins.blocks())
        cls.prompts = twins.roots()
        cls.trial = read(study.ROOT / "twins-pilot.json")

    def test_assignment_and_capture(self):
        design = read(study.ROOT / "twins-design.json")
        self.assertEqual(twins.design(), design)
        self.assertEqual(self.trial["design"], hash_value(design))
        self.assertIsNone(self.trial["telemetry"])
        self.assertEqual(len(self.blocks), 8)
        self.assertEqual(len({hash_value(p) for p in self.prompts.values()}), 32)
        location = {b.id: (i, j) for i, block in enumerate(self.blocks) for j, b in enumerate(block)}
        self.assertEqual(len(location), 32)
        groups = design["groups"]
        self.assertEqual(set(groups), set("12345678"))
        keys = [key for group in groups.values() for key in group]
        self.assertCountEqual(keys, list(location))
        for group in groups.values():
            self.assertEqual(len({location[key][0] for key in group}), 4)
            self.assertCountEqual([location[key][1] for key in group], range(4))
        self.assertEqual([row["request"] for row in self.trial["rows"]],
                         [hash_value(self.prompts[key]) for key in keys])
        self.assertEqual(set(twins.replay(self.trial)), set(location))
        # Exercise collection without reading any local pilot working directory.
        sources = {twins.WORK / (g + ".json"): ["close"] * len(group) for g, group in groups.items()}
        with patch.object(twins, "read", side_effect=sources.__getitem__):
            mock_trial = twins.gather()
        self.assertEqual(twins.replay(mock_trial), dict.fromkeys(keys, "close"))

    def test_public_interventions_have_no_other_cues(self):
        fields = Counter()
        for block in self.blocks:
            views = {}
            for b in block:
                prompt = self.prompts[b.id]
                for bits in product((0, 1), repeat=2):
                    self.assertEqual(protocol.observation(b, bits, ())[0], prompt)
                view = parse(prompt["messages"][-1]["content"])
                queues = view["queues"]
                # Changing time can also change the legal action menu and schema.
                legal = ["close"]
                for key, q in zip("ABCD", b.queues, strict=True):
                    if q.cost <= b.budget:
                        legal.append("book " + key)
                    if None in (q.owner, q.schedule):
                        legal.append("read " + key)
                body = dict(queues=queues, original_minutes=b.budget, remaining_minutes=b.budget,
                            legal=sorted(legal), history=[])
                self.assertEqual(prompt, packet(protocol.GUIDE, body, dict(action=sorted(legal))))
                views[b.id] = queues
            for low, high in (block[:2], block[2:]):
                self.assertLess(low.budget, high.budget)
                self.assertEqual(low.queues, high.queues)
                self.assertEqual(views[low.id], views[high.id])
            for off, on in zip(block[:2], block[2:], strict=True):
                self.assertEqual(off.budget, on.budget)
                a, b = views[off.id], views[on.id]
                changes = [(pos, k) for pos in a for k in a[pos] if a[pos][k] != b[pos][k]]
                self.assertEqual(len(changes), 1)
                pos, field = changes[0]
                self.assertIn(field, ("owner_letter", "schedule_letter"))
                self.assertNotIn("unread", (a[pos][field], b[pos][field]))
                masked = deepcopy(a)
                masked[pos][field] = b[pos][field]
                self.assertEqual(masked, b)
                fields[field] += 1
        self.assertEqual(fields, {"owner_letter": 8, "schedule_letter": 8})

    def test_strict_outcomes_require_reading_the_toggled_letter(self):
        grades = desks.load()
        blind_ceiling = hits = 0
        for block in self.blocks:
            best = []
            for b in block:
                costs = tuple(q.cost for q in b.queues)
                gains = tuple(payoffs(b, grades))
                reference = exhaustive(costs, gains, b.budget)
                self.assertEqual(frontier.solve(costs, gains, b.budget), reference)
                self.assertEqual(len(reference["first"]), 1)
                best.append(reference["first"][0])
            self.assertNotEqual(best[0], best[1])
            self.assertNotEqual(best[2], best[3])
            for i in (0, 1):
                pair = block[i], block[i+2]
                self.assertNotEqual(best[i], best[i+2])
                # Exhaust all shared first actions on the two identical masked views.
                legal = [parse(self.prompts[b.id]["messages"][-1]["content"])["legal"] for b in pair]
                self.assertEqual(legal[0], legal[1])
                matches = {a: int(a == best[i]) + int(a == best[i+2]) for a in legal[0]}
                self.assertEqual(max(matches.values()), 1)
                blind_ceiling += max(matches.values())
                short, other = (shortcuts.choose(b, (), {}) for b in pair)
                self.assertEqual(short, other)
                hits += matches[short]
        self.assertEqual(blind_ceiling, 16)
        self.assertEqual(hits, blind_ceiling)

    def test_transcript_binding_and_invalid_moves(self):
        for mutation in ("design", "hash", "duplicate", "order", "missing", "extra", "nontext", "usage"):
            data = deepcopy(self.trial)
            rows = data["rows"]
            if mutation == "design":
                data["design"] = "different"
            elif mutation == "hash":
                rows[0]["request"] = "different"
            elif mutation == "duplicate":
                rows[1] = rows[0]
            elif mutation == "order":
                rows[0], rows[1] = rows[1], rows[0]
            elif mutation == "missing":
                rows.pop()
            elif mutation == "extra":
                rows.append(rows[0])
            elif mutation == "nontext":
                rows[0]["action"] = None
            else:
                data["telemetry"] = {}
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                twins.replay(data)
        data = deepcopy(self.trial)
        data["rows"][0]["action"] = "read Z"
        self.assertEqual(twins.replay(data)[twins.groups()["1"][0]], "invalid")
