"""End-to-end offline reconstruction of both the paired study and its follow-up."""
from pathlib import Path
import unittest

from upkeepbench.continuity import diagnostics, study
from upkeepbench.watch.study import read
from scripts.continuity_report import evidence, prepare

ROOT = Path(__file__).resolve().parents[1] / "studies" / "continuity-v0.7"


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = study.check(ROOT)
        cls.extra = study.check_followup(ROOT)

    def test_replay_and_intervention_counts(self):
        self.assertEqual(self.data["audit"]["executions"], 4608)
        self.assertEqual(self.data["audit"]["installations"], 768)
        self.assertEqual(self.data["audit"]["batches"], 96)
        self.assertEqual(self.data["pilot"]["history"]["strict"], 64)
        for name in ("large", "granite"):
            self.assertEqual(self.data["usage"][name]["calls"], 224)
            rows = self.data["models"][name]["arms"]
            self.assertEqual(rows["history"]["strict"], 0)
            self.assertEqual(rows["note"]["unnecessary"], 64)
            self.assertEqual(rows["erased"]["both"], 0)
        rule = self.data["models"]["receipt"]["arms"]
        self.assertEqual([rule[k]["strict"] for k in ("history", "note", "erased", "swapped")],
                         [64, 64, 7, 0])
        self.assertEqual([self.extra[k]["strict"] for k in ("large", "granite")], [2, 0])

    def test_paired_input_drift_and_component_denominators(self):
        results = diagnostics.evaluate(ROOT, self.data)
        self.assertEqual(results["granite"]["note_equals_erased"], 63)
        self.assertEqual(results["granite"]["same_reply"], 55)
        for key, record in results.items():
            for arm, phases in record["arms"].items():
                rows = self.data["models"][key]["rows"]
                for phase, stats in phases.items():
                    total = stats["total"]
                    self.assertEqual(total["needed"] + total["intact"], 320)
                    self.assertLessEqual(total["damaged"], total["intact"])
                    self.assertLessEqual(total["repaired"], total["needed"])
                    self.assertEqual(total["redundant"], sum(
                        op == phase for row in rows for op, field in row["arms"][arm]["redundant"]))

    def test_viewer_examples_show_disagreements_when_present(self):
        proof = evidence(self.data, ROOT / "executions.json")
        self.assertEqual(len(proof), 64)
        public = prepare(self.data, self.extra)
        for name, model in public["models"].items():
            for pair in model["pairs"]:
                for row in pair:
                    key = f"{row['family']}-{row['pair']}-{row['side']}"
                    for record in row["arms"].values():
                        case = proof[key]["examples"][record["current"] + record["next"]]
                        self.assertEqual(case["expected"] == case["observed"],
                                         record["immediate"] and record["delayed"])
                        self.assertEqual(case["user"], case["request"]["user"])

    def test_every_json_file_is_covered(self):
        for root in [ROOT, ROOT / "handoff"]:
            self.assertEqual(set(read(root / "sha256.json")),
                             {p.name for p in root.glob("*.json")} - {"sha256.json"})
