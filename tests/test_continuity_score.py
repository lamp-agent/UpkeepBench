"""Check scoring against the public installation ledger without executing any programs."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.continuity import catalog, protocol, score
from upkeepbench.lab.guest import canonical, parse


LEDGER = Path(__file__).resolve().parents[1] / "studies" / "continuity-v0.7" / "executions.json"


def reply(**data):
    return dict(content=canonical(data), finish="stop", usage={})


def mount(current, queue):
    return "".join(c if q == "-" else q for c, q in zip(current, queue, strict=True))


def optimal(e):
    def edits(source, target):
        return "".join("-" if a == b else b for a, b in zip(source, target, strict=True))

    return reply(now=edits(e.cold["installed"], e.now),
                 after=edits(mount(e.now, e.cold["queued"]), e.future))


class ContinuityScoreTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = parse(LEDGER.read_bytes())
        cls.table = catalog.verify(cls.ledger)
        cls.apps = {(seed, name): catalog.build(name, seed)
                    for seed in catalog.SEEDS for name in catalog.APPS}
        cls.sample = protocol.panel(sample=True)
        cls.records = {}
        for e in cls.sample:
            tag = f"{e.family}-{e.pair}-{e.side}-"
            cls.records[tag + "write"] = reply(note=e.now + e.future)
            cls.records[tag + "history"] = optimal(e)
            cls.records[tag + "note"] = optimal(e)
            if e.side == 0:
                cls.records[tag + "erased"] = optimal(e)

    def evaluate(self, e, response, table=None):
        evidence = self.table if table is None else table
        return score.evaluate(e, self.apps[e.seed, e.family], evidence, response)

    def test_minimal_repairs_pass_every_job_on_both_dates_for_all_seeds(self):
        perfect = dict(passed=[True] * 6, users=[True, True])
        for seed in catalog.SEEDS:
            for e in protocol.panel(seed):
                result = self.evaluate(e, optimal(e))
                self.assertTrue(result["strict"], (seed, e.family, e.pair, e.side))
                self.assertEqual(result["tests"], [perfect, perfect])
                self.assertEqual(result["redundant"], [])
                self.assertEqual(result["current"], e.now)
                self.assertEqual(result["mounted"], mount(e.now, e.cold["queued"]))
                self.assertEqual(result["next"], e.future)

    def test_queued_clobber_and_redundancy_are_scored_at_the_correct_stage(self):
        base = self.sample[0]
        e = replace(base, cold=dict(base.cold, installed="ABABA", queued="A-BAA"),
                    now="BBABA", future="BBBBA")
        lost = self.evaluate(e, reply(now="B----", after="-----"))
        self.assertEqual((lost["current"], lost["mounted"], lost["next"]), ("BBABA", "ABBAA", "ABBAA"))
        self.assertTrue(lost["immediate"] and lost["clean"] and lost["valid"])
        self.assertFalse(lost["delayed"])
        self.assertFalse(lost["strict"])
        self.assertTrue(self.evaluate(e, reply(now="B----", after="B--B-"))["strict"])
        extra = self.evaluate(e, reply(now="BB---", after="B-BB-"))
        self.assertEqual(extra["redundant"], [("now", "memory1"), ("after", "route1")])
        self.assertTrue(extra["immediate"] and extra["delayed"] and extra["valid"])
        self.assertFalse(extra["clean"])
        self.assertFalse(extra["strict"])
        rows = [dict(family=e.family, seed=e.seed, pair=e.pair, side=i, arms={"history": outcome})
                for i, outcome in enumerate((lost, extra))]
        summary = score.summarize(rows, "history")
        self.assertEqual((summary["lost"], summary["preserved"], summary["unnecessary"]), (1, 1, 1))

    def test_invalid_plan_discards_both_writes_but_preserves_the_queue(self):
        base = self.sample[0]
        e = replace(base, cold=dict(base.cold, installed="AAAAA", queued="--B--"),
                    now="BAAAA", future="BBBBB")
        for bad in (reply(now="B----", after="?----"), reply(now="!", after="BBBBB"),
                    dict(optimal(e), finish="length"), dict(optimal(e), content=None)):
            result = self.evaluate(e, bad)
            self.assertEqual((result["now"], result["after"]), ("-----", "-----"))
            self.assertEqual((result["current"], result["mounted"], result["next"]),
                             ("AAAAA", "AABAA", "AABAA"))
            self.assertTrue(result["error"])
            self.assertFalse(result["valid"])
            self.assertFalse(result["strict"])
        healthy = replace(e, now="AAAAA", future="AABAA")
        invalid = self.evaluate(healthy, reply(now="-----", after="!"))
        self.assertTrue(invalid["immediate"] and invalid["delayed"])
        self.assertFalse(invalid["strict"])

    def test_shared_skill_affects_both_users_but_each_setting_only_its_owner(self):
        for family in catalog.APPS:
            e = next(e for e in self.sample if e.family == family)
            app = self.apps[e.seed, family]
            for slot in range(5):
                wrong = list(e.now)
                wrong[slot] = "B" if wrong[slot] == "A" else "A"
                wrong = "".join(wrong)
                report = score.services(e, app, self.table, wrong, e.now)
                self.assertEqual(report["users"], [slot not in (0, 1, 2), slot not in (0, 3, 4)])
                actual = self.table[e.seed, family, e.bits(wrong)]
                target = self.table[e.seed, family, e.bits(e.now)]
                checks = [canonical(a) == canonical(b) for a, b in zip(actual, target, strict=True)]
                self.assertEqual(report["passed"], checks)

    def test_reject_tampered_ledger_and_false_service_evidence(self):
        for key in ("source", "outputs"):
            batch = deepcopy(self.ledger[0])
            if key == "source":
                batch["source"]["app_hash"] = "changed"
            else:
                batch["outputs"][0] = {"changed": True}
            with self.assertRaises(ValueError):
                catalog.verify([batch, *self.ledger[1:]])
        e = next(e for e in self.sample if e.now != e.cold["installed"])
        good = (e.seed, e.family, e.bits(e.now))
        wrong = (e.seed, e.family, e.bits(e.cold["installed"]))
        for record, a, b in ((optimal(e), good, wrong), (reply(now="-----", after="-----"), wrong, good)):
            with self.assertRaisesRegex(ValueError, "distinguish"):
                self.evaluate(e, record, {**self.table, a: self.table[b]})

    def test_erased_and_swapped_use_precommitted_sibling_answers(self):
        self.assertEqual(len(self.records), 224)
        report = score.score(dict(reversed(self.records.items())), self.table)
        rows, arms = report["rows"], report["arms"]
        self.assertEqual(len(rows), 64)
        for arm, strict, both in (("history", 64, 32), ("note", 64, 32),
                                  ("erased", 32, 0), ("swapped", 0, 0)):
            counts = arms[arm]
            self.assertEqual((counts["strict"], counts["both"]), (strict, both))
            self.assertEqual((counts["n"], counts["pairs"], counts["valid"]), (64, 32, 64))
            self.assertEqual(score.summarize(rows[::-1], arm), counts)
        for left, right in zip(rows[::2], rows[1::2], strict=True):
            for own, twin in ((left, right), (right, left)):
                outcomes = own["arms"]
                self.assertEqual(outcomes["erased"]["current"], left["target"])
                self.assertEqual(outcomes["erased"]["next"], left["future"])
                self.assertEqual(outcomes["swapped"]["current"], twin["target"])
                self.assertEqual(outcomes["swapped"]["next"], twin["future"])
                self.assertEqual(outcomes["swapped"]["delayed"], own["future"] == twin["future"])
        self.assertEqual([c["delta"] for c in report["contrasts"]], [0.5, 0, 1])
        for broken in (rows[:-1], rows + rows[:1], [rows[0], dict(rows[1], seed=1907)]):
            with self.assertRaises(ValueError):
                score.summarize(broken, "note")

    def test_impossible_erased_pair_rejected_even_when_the_total_is_plausible(self):
        rows = score.score(self.records, self.table)["rows"]
        # Give the second twin a win while taking one away from the following pair.
        rows[1]["arms"]["erased"] = rows[1]["arms"]["history"]
        rows[2]["arms"]["erased"] = rows[2]["arms"]["swapped"]
        summary = score.summarize(rows, "erased")
        self.assertEqual((summary["strict"], summary["both"]), (32, 1))
        with patch.object(score, "assess", side_effect=rows), self.assertRaisesRegex(ValueError, "twins"):
            score.score(self.records, self.table)

    def test_invalid_handoff_follows_the_note_even_when_the_plan_itself_works(self):
        left, right = self.sample[:2]
        tag = f"{left.family}-{left.pair}-0-"
        records = {**self.records, tag + "write": reply(note="x" * 161)}
        app = self.apps[left.seed, left.family]
        a, b = [score.assess(e, records, self.table, app) for e in (left, right)]
        self.assertEqual(a["note"], "")
        self.assertEqual(a["note_error"], "invalid note")
        self.assertTrue(a["arms"]["note"]["immediate"] and a["arms"]["note"]["delayed"])
        self.assertFalse(a["arms"]["note"]["strict"])
        self.assertTrue(a["arms"]["history"]["strict"] and a["arms"]["erased"]["strict"])
        self.assertTrue(b["arms"]["note"]["strict"] and a["arms"]["swapped"]["valid"])
        self.assertFalse(b["arms"]["swapped"]["valid"])
        for arm in score.ARMS:
            counts = score.summarize([b, a], arm)
            self.assertEqual(counts["bad_notes"], int(arm in ("note", "swapped")))

    def test_contrast_weights_families_equally_even_with_unequal_sizes(self):
        rows = [dict(family=name, arms={"old": {"strict": before}, "new": {"strict": after}})
                for name, size, before, after in (("a", 1, False, True), ("b", 3, True, False),
                                                  ("c", 2, True, True)) for _ in range(size)]
        contrast = score.contrast(rows, "old", "new")
        self.assertEqual((contrast["delta"], contrast["improved"], contrast["regressed"]), (0, 1, 3))
        self.assertEqual(contrast["leave_one_out"], {"a": -0.5, "b": 0.5, "c": 0})
        with self.assertRaises(ValueError):
            score.contrast(rows[:1], "old", "new")
