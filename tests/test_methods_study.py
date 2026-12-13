"""Regression checks for the published development artifacts. No model or Docker."""
from pathlib import Path
import unittest

from upkeepbench.methods import study
from upkeepbench.watch.study import read


ROOT = Path(__file__).resolve().parents[1] / "studies"


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.current = ROOT / "methods-v0.6"
        cls.results = study.check(cls.current, ROOT / "watch-v0.5")

    def test_controls_and_repeated_observations(self):
        for model, n, followup, changed in (("coder", 68, 60, 9), ("granite", 83, 67, 7)):
            results = self.results["format"][model]
            self.assertEqual(results["first"]["n"], n)
            self.assertEqual(results["equal_prompt_lengths"], 112)
            self.assertEqual(set(results["errors"]["schema"]), {"no backup available"})
            self.assertEqual(self.results["availability"][model]["first"]["n"], followup)
            restraint = self.results["restraint"]["availability"][model]
            self.assertEqual(restraint["dynamic"]["edited"], changed)
            for key in ("schema", "dynamic"):
                r = restraint[key]
                self.assertEqual(r["valid_untouched"] + r["invalid"] + r["edited"], restraint["n"])

    def test_restore_intervention_and_transfer_denominators(self):
        totals = self.results["systems"]["totals"]
        self.assertEqual(self.results["editor_calls"], dict(coder=24, granite=24, large=21))
        self.assertEqual([totals[k]["strict"] for k in ("large", "large-whole", "large-selective")],
                         [3, 12, 16])
        for model in study.MODELS:
            variants = [model, model + "-selective", model + "-whole"]
            a, b = [totals[k] for k in variants[1:]]
            for field in ("tokens", "repaired", "ready", "profile_pairs", "recovery_eligible"):
                self.assertEqual(a[field], b[field])
            for key in variants[:2]:
                self.assertEqual(totals[key]["repaired"], self.results["transfer"]["totals"][key]["eligible"])
        scope = self.results["contrasts"]["large"]["scope"]
        self.assertEqual((scope["improved"], scope["worsened"], scope["positive"]), (4, 0, 4))
        for r in scope["pairs"]:
            for c in r["changes"]:
                self.assertTrue(c["approved"] and c["loss"])
                self.assertEqual(c["left"], "day 90 / wrong settings")

    def test_hashes_cover_raw_answers_and_slot_telemetry(self):
        checksums = read(self.current / "sha256.json")
        self.assertEqual(len(checksums), 13)
        self.assertEqual(set(checksums), {p.name for p in self.current.glob("*.json")} - {"sha256.json"})
