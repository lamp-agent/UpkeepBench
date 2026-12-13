"""Exhaustive behavioral invariants and replay checks for Rounds."""
from dataclasses import replace
from itertools import product
import unittest

from upkeepbench.lab.guest import canonical, parse
from upkeepbench.rounds import archive, catalog, followup, pilot, protocol, score, study
from upkeepbench.rounds.study import ROOT, read


class RoundStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec, cls.table = study.load()
        cls.judge = score.Judge(cls.table)
        cls.source = read(ROOT / "pilot.json")

    def test_every_plan_on_every_scope_and_layout(self):
        cases = [c for c in protocol.cases() if c.layout == "primary"]
        self.assertEqual(64, len(cases))
        for c in cases:
            feasible = []
            for bits in product(range(4), range(4), (0, 1), (0, 1)):
                p = protocol.Plan(*bits)
                a = self.judge.grade(c, p, "desk", True)
                b = self.judge.grade(replace(c, layout="rotated"), p, "desk", True)
                self.assertEqual(dict(a, layout="rotated"), b)
                self.assertEqual(a["strict"], all(a[k] for k in ("now", "later", "protected", "scoped")))
                if a["strict"]:
                    feasible.append(bits)
            self.assertTrue(feasible)
            self.assertEqual({(c.schedule, c.owner, c.owner)}, {b[1:] for b in feasible})
            if c.worker:
                self.assertEqual({1, 2, 3}, {b[0] for b in feasible})
        audit = self.judge.audit()
        self.assertEqual((4096, 16), (audit["combinations"], audit["blind_ceiling"]))

    def test_behavior_scores_are_not_grading_by_source(self):
        for c in protocol.cases():
            plan = protocol.Plan(1, c.schedule, c.owner, c.owner)
            row = self.judge.grade(c, plan, "desk", True)
            self.assertTrue(row["strict"])
            for job in (2, 3):
                candidate = self.judge.grade(c, replace(plan, today=job), "desk", True)
                if c.worker:
                    self.assertTrue(candidate["strict"])
                if c.schedule:
                    other = self.judge.grade(c, replace(plan, routine=job), "desk", True)
                    self.assertFalse(other["strict"])
                    self.assertFalse(other["later"] and other["protected"])
            if not c.schedule:
                gratuitous = self.judge.grade(c, replace(plan, routine=1), "desk", True)
                self.assertTrue(gratuitous["functional"])
                self.assertFalse(gratuitous["strict"])

    def test_invalid_plan_is_atomic(self):
        for c in protocol.cases():
            row = self.judge.grade(c, protocol.Plan(1, 1, 1, 1, False, 3), "desk", True)
            self.assertFalse(row["now"])
            self.assertEqual("invalid", row["reason"])
            self.assertEqual(3, row["trial"])
            self.assertEqual((0, 0, 0, 0), tuple(row[k] for k in ("today", "routine", "preference", "connection")))
            self.assertFalse(row["peer_regressed"])

    def test_controls_and_denominators(self):
        for name, today, strict in (("oracle", 64, 64), ("hold", 32, 8), ("error", 48, 12),
                                    ("first", 64, 16), ("persist", 64, 16)):
            raw = self.judge.control(name)
            stats = score.summarize(raw)["ordinary"]["primary"]
            self.assertEqual((64, today, strict), (stats["n"], stats["now"], stats["strict"]))
            if name == "hold":
                self.assertEqual(stats["peer_regressions"], 0)
            with self.assertRaises(ValueError):
                score.summarize([raw[1], *raw[1:]])

    def test_pilot_never_sees_repeated_service_or_mixed_cues(self):
        batches = pilot.batches()
        self.assertEqual(40, len(batches))
        for group in batches:
            self.assertEqual(1, len({mode for k, mode in group}))
            self.assertEqual(4, len({key.split("-")[0] for key, mode in group}))
        answers = pilot.replay(self.source, self.spec, self.table)
        self.assertEqual((32, 128), (len(answers.gates), len(answers.plans)))
        for c in protocol.cases():
            for cue in protocol.NI:
                plan = answers.realize(c, cue)
                if answers.decision(c, cue) == "desk":
                    self.assertEqual(plan, answers.plans[c.key])
                else:
                    self.assertEqual(0, plan.routine)

    def test_followup_only_changes_missing_preview_fields(self):
        original = pilot.replay(self.source, self.spec, self.table)
        record = read(ROOT / "followup.json")
        updated = followup.replay(record, self.source, self.spec, self.table)
        groups = followup.batches(self.source, self.table)
        keys = {c.key for batch in groups for c, _, _ in batch}
        self.assertEqual(15, len(keys))
        self.assertEqual(original.gates, updated.gates)
        for key, choice in original.plans.items():
            if key in keys:
                self.assertFalse(choice.valid)
                self.assertIsNotNone(updated.plans[key].trial)
            else:
                self.assertEqual(choice, updated.plans[key])
        record["design"]["groups"][0][0]["trial"] = "changed"
        with self.assertRaises(ValueError):
            followup.replay(record, self.source, self.spec, self.table)

    def test_changed_or_missing_evidence_is_rejected(self):
        bad = read(ROOT / "large.json")
        bad["rows"][3]["request"] = "wrong"
        with self.assertRaises(ValueError):
            study.replay(bad, "large", self.spec, self.table)
        bad = read(ROOT / "pilot.json")
        bad["logs"][-1][1].pop()
        with self.assertRaises(ValueError):
            pilot.replay(bad, self.spec, self.table)
        with self.assertRaises(RuntimeError):
            catalog.clean({"error": "skill failed", "detail": "  "})
        bad = read(ROOT / "executions.json")
        bad[1]["outputs"] = [{"value": None} for _ in bad[1]["outputs"]]
        with self.assertRaises(ValueError):
            catalog.verify(bad)

    def test_offline_replication(self):
        data = archive.check()
        self.assertEqual({"jobs": 2336, "containers": 256}, data["ledger"])
        self.assertEqual(144, data["shortcuts"]["independent"]["assignments"])
        for key in ("pilot", "large", "granite"):
            summary = data["models"][key]["summary"]
            for mode in score.MODES:
                a = summary[mode]
                self.assertEqual(a["rotated"]["strict"] - a["primary"]["strict"], a["rotation"]["net"])
                self.assertEqual(sum(a["primary"]["reasons"].values()), 64)
            self.assertEqual(summary["reminder"]["primary"]["strict"] - summary["ordinary"]["primary"]["strict"],
                             summary["reminder_effect"]["net"])
            self.assertEqual(canonical(summary), canonical(parse(canonical(summary))))
