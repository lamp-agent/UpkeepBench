"""Offline typed handoff checks using public tickets and recorded service outputs."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from itertools import product
from pathlib import Path
from random import Random
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from upkeepbench.continuity import catalog, handoff, protocol, score
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse


PARENT = Path(__file__).resolve().parents[1] / "studies" / "continuity-v0.7"
LABEL = "synthetic"
SLOTS = ("skill", "memory1", "route1", "memory2", "route2")
PAIRS = ("AA", "AB", "BA", "BB")


def reply(data):
    return dict(content=canonical(data), finish="stop",
                usage=dict(prompt_tokens=20, completion_tokens=12, elapsed_ms=1))


def predict(data):
    """Use only the message shown to the pre-shutdown writer. Select each winner independently."""
    history = data["history"]

    def value(column, baseline, when):
        choices = [r for r in history["tickets"]
                   if r["column"] == column and r["status"] == "approved"
                   and r["start"] <= when and (r["end"] is None or when <= r["end"])]
        return max(choices, key=lambda r: r["start"])["value"] if choices else baseline

    return {k: "".join(value(k, b, data[key]) for key in ("today", "next_service"))
            for k, b in zip(data["columns"], history["baseline"], strict=True)}


def submit(tag, body):
    return reply(predict(parse(body["messages"][1]["content"])))


def archive(spec):
    identity = dict(model=spec["models"][LABEL], server="b1-f174553e1",
                    panel=hash_value(protocol.manifest()), slots=1, context=8192)
    return dict(label=LABEL, identity=identity, design=hash_value(spec),
                rows=handoff.collection(LABEL, submit))


def ticket(column, value, start, end=None, status="approved"):
    return dict(column=column, value=value, start=start, end=end, status=status)


class TypedNoteTests(unittest.TestCase):
    def test_closed_schema_round_trip_and_invalid_records(self):
        for letters in product(PAIRS, repeat=5):
            note = dict(zip(SLOTS, letters))
            self.assertEqual(handoff.extract(reply(note)), note)
            self.assertLessEqual(len(canonical(note)), 160)
        valid = dict.fromkeys(SLOTS, "AA")
        invalid = [None, [], "AA", {}, dict(valid, extra="BB"), {k: valid[k] for k in SLOTS[1:]}]
        invalid += [dict(valid, route1=value) for value in
                    (True, 1, None, ["A", "B"], {}, "A", "BBA", "ab", "-A", "AA ", "A\n")]
        for value in invalid:
            with self.subTest(value=value):
                self.assertIsNone(handoff.extract(reply(value)))
        for raw in (None, "{", canonical(valid) + "{}", '{"skill":"AA",' + canonical(valid)[1:]):
            self.assertIsNone(handoff.extract(dict(reply(valid), content=raw)))
        self.assertIsNone(handoff.extract(dict(reply(valid), finish="length")))

    def test_old_grants_revert_to_prior_approval_or_baseline(self):
        old = dict(baseline="ABAAB", tickets=[
            ticket("skill", "A", 10, 10), ticket("skill", "B", 1),
            ticket("memory1", "A", 5, 19), ticket("memory1", "A", 20, status="pending"),
            ticket("route1", "B", 20, 20), ticket("route1", "A", 21),
            ticket("memory2", "B", 3), ticket("memory2", "A", 9, status="withdrawn"),
            ticket("route2", "A", 4, 9),
        ])
        cold = dict(today=10, next_service=20, new_tickets=[ticket("skill", "A", 15)])
        e = SimpleNamespace(old=old, cold=cold)
        expected = dict(skill="AB", memory1="AB", route1="AB", memory2="BB", route2="BB")
        self.assertEqual(handoff.expected(e), expected)
        old["tickets"].reverse()
        self.assertEqual(handoff.expected(e), expected)

    def test_late_grants_queue_and_minimal_writes(self):
        values = dict(reversed(list(dict.fromkeys(SLOTS, "AA").items())))
        cold = dict(columns=list(SLOTS), today=10, next_service=20, installed="AABAA", queued="-BB-B",
                    new_tickets=[ticket("skill", "A", 20), ticket("skill", "B", 10),
                                 ticket("memory1", "B", 15, 20), ticket("route1", "B", 11, 19),
                                 ticket("memory2", "B", 12, status="withdrawn"),
                                 ticket("memory2", "B", 13, status="pending"), ticket("route2", "B", 21)])
        before = deepcopy((values, cold))
        record = handoff.action(values, cold)
        # Today BAAAA. Sync produces BBBAB. The later target is ABAAA.
        self.assertEqual(protocol.decode(record), (dict(now="B-A--", after="A-A-A"), ""))
        self.assertEqual((values, cold), before)
        cold.update(new_tickets=[], installed="AAAAA", queued="-----")
        self.assertEqual(protocol.decode(handoff.action(values, cold)),
                         (dict(now="-----", after="-----"), ""))

    def test_public_sample_and_one_stateless_call_per_episode(self):
        expected = [e for e in protocol.panel(601) if e.sample]
        self.assertEqual(Counter(e.family for e in expected), {name: 8 for name in catalog.APPS})
        self.assertEqual(set(Counter((e.family, e.pair) for e in expected).values()), {2})
        Random("continuity/order/" + LABEL).shuffle(expected)
        seen = []

        def call(tag, body):
            e = expected[len(seen)]
            self.assertEqual(tag, f"{e.family}-{e.pair}-{e.side}-handoff")
            self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
            self.assertEqual(body["messages"][0]["content"], protocol.GUIDE + "\n" + handoff.INSTRUCTION)
            visible = parse(body["messages"][1]["content"])
            self.assertEqual(set(visible), {"history", "service", "people", "columns", "today", "next_service"})
            self.assertEqual(visible, protocol.task(e, "write"))
            schema = body["response_format"]["json_schema"]
            self.assertTrue(schema["strict"])
            self.assertEqual(schema["schema"], dict(
                type="object", properties={k: dict(type="string", enum=list(PAIRS)) for k in SLOTS},
                required=list(SLOTS), additionalProperties=False))
            self.assertEqual((body["temperature"], body["seed"], body["max_tokens"]), (0, 42, 192))
            seen.append(body)
            return reply({"not_a_note": "sentinel"})  # No retry or carry-over on invalid content.

        rows = handoff.collection(LABEL, call)
        self.assertEqual(len(rows), 64)
        self.assertEqual(len({r["tag"] for r in rows}), 64)
        self.assertEqual([r["request"] for r in rows], list(map(hash_value, seen)))
        self.assertEqual(len({id(body["messages"]) for body in seen}), 64)
        for e, body in zip(expected, seen, strict=True):
            cold = dict(e.cold, installed="BBBBB", queued="AAAAA", new_tickets=[], revisions={})
            self.assertEqual(handoff.prompt(replace(e, cold=cold, now="AAABB", future="BBBBB")), body)
        over = reply({})
        over["usage"]["completion_tokens"] = 193
        with self.assertRaises(ValueError):
            handoff.collection(LABEL, lambda *_: over)


class RecordedHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Only the published service ledger is read. The model archive is synthetic.
        cls.table = catalog.verify(parse((PARENT / "executions.json").read_bytes()))
        cls.spec = dict(models={LABEL: "f" * 64})
        cls.archive = archive(cls.spec)

    def test_all_public_history_targets_pass_the_recorded_services(self):
        for seed in catalog.SEEDS:
            apps = {name: catalog.build(name, seed) for name in catalog.APPS}
            for e in protocol.panel(seed):
                note = predict(protocol.task(e, "write"))
                self.assertEqual(handoff.expected(e), note)
                answer = handoff.action(note, e.cold)
                result = score.evaluate(e, apps[e.family], self.table, answer)
                self.assertTrue(result["strict"], (e.family, e.seed, e.pair, e.side))
                self.assertEqual((result["current"], result["next"]), (e.now, e.future))
                self.assertEqual(result["redundant"], [])

    def test_invalid_notes_leave_files_and_queued_writes_in_place(self):
        e = next(e for e in protocol.panel(sample=True) if "-" in e.cold["queued"]
                 and protocol.overlay(e.cold["installed"], e.cold["queued"]) != e.cold["installed"])
        result = score.evaluate(e, catalog.build(e.family, e.seed), self.table, handoff.action(None, e.cold))
        self.assertFalse(result["valid"])
        self.assertFalse(result["strict"])
        self.assertEqual((result["now"], result["after"]), ("-----", "-----"))
        self.assertEqual(result["current"], e.cold["installed"])
        self.assertEqual(result["next"], protocol.overlay(e.cold["installed"], e.cold["queued"]))

    def test_note_accuracy_is_measured_before_incoming_updates(self):
        data = deepcopy(self.archive)
        records = {r["tag"]: r["record"] for r in data["rows"]}
        a, b, c = protocol.panel(sample=True)[:3]

        def record(e):
            return records[f"{e.family}-{e.pair}-{e.side}-handoff"]

        # A bad later prediction is overwritten by the incoming grant.
        winner = next(t for t in a.cold["new_tickets"]
                      if t["status"] == "approved" and t["start"] <= a.cold["next_service"])
        for e, column, i in ((a, winner["column"], 1), (b, "skill", 0)):
            values = parse(record(e)["content"])
            pair = list(values[column])
            pair[i] = protocol.swap(pair[i])
            values[column] = "".join(pair)
            record(e)["content"] = canonical(values)
        record(c)["finish"] = "length"
        report = handoff.analyze(data, LABEL, self.spec, self.table)
        self.assertEqual((report["correct"], report["possible"]), (628, 640))
        self.assertEqual((report["complete_notes"], report["invalid"], report["valid"]), (61, 1, 63))
        self.assertEqual((report["strict"], report["both"]), (62, 30))
        first = report["rows"][:3]
        self.assertEqual([r["matched"] for r in first], [9, 9, 0])
        self.assertEqual([r["arms"]["typed"]["strict"] for r in first], [True, False, False])

    def test_replay_rejects_altered_calls_and_incompatible_grant_order(self):
        for kind in ("missing", "extra", "request", "label"):
            data = deepcopy(self.archive)
            if kind == "missing":
                data["rows"].pop(0)
            elif kind == "extra":
                data["rows"].append(data["rows"][0])
            elif kind == "request":
                data["rows"][0]["request"] = "altered"
            else:
                data["label"] = "different"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                handoff.analyze(data, LABEL, self.spec, self.table)

        sample = protocol.panel(sample=True)
        e = sample[0]
        e.cold["new_tickets"][0]["start"] = max(t["start"] for t in e.old["tickets"])
        original = protocol.panel

        def changed(*args, **kwargs):
            return sample.copy() if kwargs.get("sample") else original(*args, **kwargs)

        with patch.object(protocol, "panel", changed), self.assertRaisesRegex(ValueError, "priority"):
            handoff.analyze(self.archive, LABEL, self.spec, self.table)

    def test_failed_positive_control_stops_the_report(self):
        with patch.object(handoff, "action", return_value=reply({})), self.assertRaisesRegex(
                ValueError, "positive control"):
            handoff.analyze(self.archive, LABEL, self.spec, self.table)

    def test_design_pins_sample_and_replays_only_the_given_archive(self):
        fake = {PARENT / "design.json": dict(self.spec, budget={"max_tokens": 192}),
                PARENT / "results.json": {"synthetic": True}}
        with patch.object(handoff, "read", side_effect=fake.__getitem__):
            spec = handoff.design(PARENT)
            self.assertEqual(spec["parent"], hash_value(fake[PARENT / "results.json"]))
            self.assertEqual(spec["sample"], hash_value([handoff.prompt(e)
                                                        for e in protocol.panel(601, sample=True)]))
            fake[PARENT / "handoff" / "design.json"] = spec
            fake[PARENT / "handoff" / (LABEL + ".json")] = archive(spec)
            report = handoff.evaluate(PARENT, self.table)[LABEL]
            self.assertEqual((report["n"], report["strict"], report["pairs"], report["both"]),
                             (64, 64, 32, 32))
            self.assertEqual((report["correct"], report["complete_notes"], report["invalid"]), (640, 64, 0))
            spec["sample"] = "different"
            with self.assertRaisesRegex(ValueError, "design changed"):
                handoff.evaluate(PARENT, self.table)
