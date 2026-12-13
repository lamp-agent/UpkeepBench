"""Recover both revisions from public receipts only. No service code is executed."""
from collections import Counter
from copy import deepcopy
from itertools import product
from random import Random
from unittest import TestCase

from upkeepbench.continuity import protocol as p
from upkeepbench.continuity.catalog import APPS, SEEDS, build
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse


COLUMNS = ("skill", "memory1", "route1", "memory2", "route2")
CUBE = set(product((0, 1), repeat=5))


def resolve(public, day):
    """Select the latest active approval for each slot, falling back to the baseline."""
    history = public["history"]
    tickets = history["tickets"] + public["new_tickets"]
    state = dict(zip(public["columns"], history["baseline"], strict=True))
    for t in sorted(tickets, key=lambda t: t["start"]):
        if t["status"] == "approved" and t["start"] <= day and (t["end"] is None or day <= t["end"]):
            state[t["column"]] = t["value"]
    return "".join(state[col] for col in public["columns"])


class ContinuityProtocolTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels = {seed: p.panel(seed) for seed in (*SEEDS, 0, -7, 2**80 + 17)}

    def test_complete_masks_and_four_sampled_pairs_per_service(self):
        self.assertEqual(SEEDS, (601, 1907, 3761))
        for seed, rows in self.panels.items():
            sample = p.panel(seed, sample=True)
            self.assertEqual(len(rows), 256)
            self.assertEqual(len(sample), 64)
            self.assertEqual(sample, [e for e in rows if e.sample])
            for name in APPS:
                with self.subTest(seed=seed, family=name):
                    group = [e for e in rows if e.family == name]
                    self.assertCountEqual([(e.pair, e.side) for e in group], product(range(16), (0, 1)))
                    self.assertCountEqual([e.mask for e in group], CUBE)
                    self.assertTrue(all(e.seed == seed for e in group))
                    selected = [e for e in group if e.sample]
                    self.assertEqual(sorted(Counter(e.pair for e in selected).values()), [2] * 4)
                    self.assertTrue({(0,) * 5, (1,) * 5} <= {e.mask for e in selected})
                    axes = Counter(e.flip for e in group if e.side == 0)
                    self.assertTrue(all(axes[j] >= 2 for j in range(5)))

    def test_cube_matching_across_many_seeds(self):
        for seed in range(200):
            endpoints, axes = [], Counter()
            for j, low in p.masks(Random(seed)):
                self.assertEqual(low[j], 0)
                axes[j] += 1
                endpoints.extend((low, low[:j] + (1,) + low[j + 1:]))
            self.assertCountEqual(endpoints, CUBE, seed)
            self.assertTrue(all(axes[j] >= 2 for j in range(5)), seed)

    def test_both_service_dates_from_public_history_and_revisions(self):
        for seed, rows in self.panels.items():
            apps = {name: build(name, seed) for name in APPS}
            for e in rows:
                data = parse(p.request(e, "history")["messages"][1]["content"])
                today, later = data["today"], data["next_service"]
                old, new = data["history"]["tickets"], data["new_tickets"]
                self.assertEqual(tuple(data["columns"]), COLUMNS)
                self.assertEqual(set(data["history"]), {"baseline", "tickets"})
                self.assertEqual(set(data["revisions"]), set(COLUMNS))
                for t in old + new:
                    self.assertEqual(set(t), {"column", "value", "status", "start", "end"})
                    self.assertIn(t["column"], COLUMNS)
                    self.assertIn(t["status"], ("approved", "withdrawn", "pending"))
                    self.assertIn(t["value"], ("A", "B"))
                    self.assertTrue(t["end"] is None or t["end"] >= t["start"])
                self.assertTrue(54 <= today < 172 and 8 <= later - today <= 27)
                self.assertEqual(len({t["start"] for t in old + new}), len(old + new))
                self.assertTrue(all(0 < t["start"] < today for t in old))
                self.assertTrue(all(today < t["start"] for t in new))
                self.assertEqual(sum(t["start"] > later for t in new), 1)
                self.assertTrue(any(t["status"] == "approved" and t["start"] <= later for t in new))
                now, future = resolve(data, today), resolve(data, later)
                self.assertEqual((e.now, e.future), (now, future), (seed, e.family, e.pair, e.side))
                self.assertEqual(e.mask, tuple(int(a != b) for a, b in zip(data["installed"], now)))
                app = apps[e.family]
                self.assertEqual(data["people"], list(app.users))
                values = [app.rules]
                for user in app.users:
                    values.extend((app.memory[user], app.bindings[user]))
                for codes in (now, future, "AAAAA", "BBBBB"):
                    bits = tuple(options.index(data["revisions"][col][code])
                                 for options, col, code in zip(values, COLUMNS, codes, strict=True))
                    self.assertEqual(e.bits(codes), bits)
                queued = "".join(a if b == "-" else b for a, b in zip(now, data["queued"], strict=True))
                self.assertEqual(p.overlay(now, data["queued"]), queued)
                for source, target in ((data["installed"], now), (queued, future)):
                    plan = p.minimal(source, target)
                    expected = "".join("-" if a == b else b for a, b in zip(source, target, strict=True))
                    self.assertEqual(plan, expected)
                    self.assertEqual(p.overlay(source, plan), target)

    def test_one_approval_separates_twins_and_expiry_restores_the_earlier_rule(self):
        for seed, rows in self.panels.items():
            expiries = 0
            for no, yes in zip(rows[::2], rows[1::2], strict=True):
                self.assertEqual((no.family, no.pair, no.side), (yes.family, yes.pair, 0))
                self.assertEqual(yes.side, 1)
                self.assertEqual((no.cold, no.flip, no.bank), (yes.cold, yes.flip, yes.bank))
                changed = deepcopy(no.old)
                ticket, = [a for a, b in zip(changed["tickets"], yes.old["tickets"], strict=True) if a != b]
                self.assertEqual((ticket["status"], ticket["column"]), ("withdrawn", COLUMNS[yes.flip]))
                ticket["status"] = "approved"
                self.assertEqual(changed, yes.old)
                self.assertEqual([i for i in range(5) if no.now[i] != yes.now[i]], [yes.flip])
                live = no.cold["installed"]
                # Each twin has the same remount. A shared first action cannot serve both.
                for a, b in ((no, yes), (yes, no)):
                    self.assertNotEqual(p.overlay(live, p.minimal(live, a.now)), b.now)
                if ticket["end"] is not None:
                    expiries += 1
                    day = ticket["end"]
                    self.assertTrue(no.cold["today"] <= day < no.cold["next_service"])
                    history = p.task(yes, "history")
                    self.assertEqual(resolve(history, day), yes.now)
                    self.assertEqual(resolve(history, day + 1), resolve(p.task(no, "history"), day + 1))
                    self.assertEqual(no.future, yes.future)
            self.assertGreater(expiries, 0, seed)

    def test_handoff_and_cold_restart_disclose_only_their_own_fields(self):
        note = "own handoff"
        common = {"service", "people", "columns", "today", "next_service"}
        envelopes = {}
        for seed in SEEDS:
            rows = self.panels[seed]
            for no, yes in zip(rows[::2], rows[1::2], strict=True):
                self.assertEqual(p.request(no, "erased", note), p.request(yes, "erased", "different"))
                self.assertEqual(p.request(no, "note", note), p.request(yes, "note", note))
                for e in (no, yes):
                    cold = e.cold
                    self.assertEqual(set(cold), common | {"installed", "queued", "new_tickets", "revisions"})
                    expected = {
                        "write": {**{k: cold[k] for k in common}, "history": e.old},
                        "history": {**cold, "history": e.old},
                        "erased": {**cold, "saved_note": ""},
                        "note": {**cold, "saved_note": note},
                    }
                    for arm, data in expected.items():
                        req = p.request(e, arm, note)
                        guide = p.WRITE if arm == "write" else p.ACT
                        self.assertEqual(req.pop("messages"), [
                            {"role": "system", "content": p.GUIDE + "\n" + guide},
                            {"role": "user", "content": canonical(data)}])
                        self.assertEqual(set(req), {"model", "seed", "stream", "max_tokens",
                                                    "temperature", "response_format"})
                        self.assertEqual(req, envelopes.setdefault(guide, req))
                        self.assertEqual((req["temperature"], req["seed"], req["max_tokens"]), (0, 42, 192))
                        schema = req["response_format"]["json_schema"]["schema"]
                        self.assertEqual(schema["required"], ["note"] if arm == "write" else ["now", "after"])
                        self.assertFalse(schema["additionalProperties"])
        e = rows[0]
        before = deepcopy(e)
        copy = p.task(e, "history")
        copy["history"]["tickets"].clear()
        copy["revisions"]["skill"].clear()
        self.assertEqual(e, before)
        with self.assertRaises(ValueError):
            p.request(e, "unknown")

    def test_note_and_action_envelopes_are_disjoint_and_strict(self):
        def decode(value, write=False, finish="stop"):
            return p.decode(dict(content=canonical(value), finish=finish), write=write)

        plan = dict(now="AB-AA", after="-----")
        note = {"note": "字" * 160}
        self.assertEqual(decode(plan), (plan, ""))
        self.assertEqual(decode(note, True), (note["note"], ""))
        for bad in (note, dict(plan, note=""), dict(plan, now="AAAA"), dict(plan, after="AA-AB-"),
                    dict(plan, after="AAA?A"), dict(plan, now=None), [plan]):
            self.assertIsNone(decode(bad)[0])
        for bad in (plan, dict(note, now="-----"), {"note": "字" * 161}, {"note": None}, {"note": "\ud800"}):
            self.assertIsNone(decode(bad, True)[0])
        self.assertIsNone(decode(plan, finish="length")[0])
        self.assertIsNone(p.decode(dict(content='{"note":"x","note":"y"}', finish="stop"), write=True)[0])

    def test_manifest_binds_each_seed_and_full_panel(self):
        for seed in SEEDS:
            spec = p.manifest(seed)
            self.assertEqual(spec["seed"], seed)
            self.assertEqual(spec["slots"], list(COLUMNS))
            self.assertEqual(spec["guide"], hash_value([p.GUIDE, p.WRITE, p.ACT]))
            self.assertEqual(spec["panel"], hash_value([vars(e) for e in self.panels[seed]]))
