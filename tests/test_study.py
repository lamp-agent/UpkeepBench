"""Observation boundaries, ablations and reproducible shortcut measurements."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from upkeepbench.study import POLICIES, decide, rollout, shuffled, sibling_mode
from upkeepbench.suite import apply, canonical, catalogue, observation
from upkeepbench.timeline import simulate


class StudyTests(unittest.TestCase):
    def test_decisions_on_individual_prompts(self):
        for seed in (0, 42, 511):
            for case in catalogue(seed).values():
                prompt = observation(case)
                original = deepcopy(prompt)
                for name in POLICIES:
                    patch = decide(prompt, name, seed)
                    apply(case, patch)
                    self.assertEqual(patch, decide({"id": "unused", **prompt}, name, seed))
                self.assertEqual(decide(prompt, "rules_no_records"), {})
                self.assertEqual(decide(prompt, "rules_shuffled", seed), decide(prompt, "rules"))
                edits = decide(prompt, "rules_one_layer")
                self.assertLessEqual(len({k.split(".")[0] for k in edits}), 1)
                self.assertEqual(prompt, original)
                changed = shuffled(prompt["allowed"], seed)
                for path, values in prompt["allowed"].items():
                    self.assertCountEqual(values, changed[path])
                self.assertEqual(changed, shuffled(prompt["allowed"], seed))

    def test_effective_dates_and_different_evidence(self):
        prompt = {"settings": {"memory": {"desk": "Jae"}},
                  "allowed": {"memory.desk": ["Jae", "Noa"]},
                  "records": ["Approved. From day 11 inclusive the desk will belong to Noa.",
                              "Ownership check."], "day": 10}
        self.assertEqual(decide(prompt, "rules"), {})
        prompt["day"] = 11
        self.assertEqual(decide(prompt, "rules"), {"memory.desk": "Noa"})
        self.assertEqual(decide(prompt, "rules_latest"), {})
        self.assertEqual(decide(prompt, "settings_only"), {})
        with self.assertRaises(ValueError):
            decide(prompt, "sibling_mode")

    def test_sibling_mode_holds_on_ties_and_separates_workflows(self):
        def item(value, task="one"):
            return {"settings": {"skill": {"desk": value}},
                    "allowed": {"skill.desk": ["x", "y"]}, "task": task}

        prompts = {"a": item("x"), "b": item("y"), "c": item("y", "two")}
        self.assertTrue(all(not p for p in sibling_mode(prompts).values()))
        prompts["d"] = item("y")
        prompts["d"]["allowed"]["skill.desk"].reverse()
        self.assertEqual(sibling_mode(prompts)["a"], {"skill.desk": "y"})

    def test_stepwise_actions_replay(self):
        for name in POLICIES:
            run = rollout(42, name)
            self.assertEqual(run, simulate(42, run["actions"]))
        self.assertEqual(rollout(42, "rules"), rollout(42, "rules_shuffled"))

    def test_public_report(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "reports" / "shortcuts.json"
            cmd = [sys.executable, "-B", "-m", "upkeepbench.study",
                   "--seed", "42", "--report", str(path)]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=True)
            self.assertIn("EXCLUDED sibling_mode", result.stdout)
            raw = path.read_text(encoding="utf-8")
            report = json.loads(raw)
            self.assertEqual(raw, canonical(report) + "\n")
            again = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            self.assertNotEqual(again.returncode, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), raw)

        self.assertEqual(report["seed"], 42)
        paired = report["paired"]
        self.assertEqual(set(paired), set(POLICIES))
        self.assertEqual(set(report["timeline"]), set(POLICIES))
        self.assertNotIn("sibling_mode", paired)
        self.assertEqual(paired["rules"], paired["rules_shuffled"])
        self.assertEqual(paired["rules"]["macro"]["joint"], 1)
        self.assertEqual(paired["rules_one_layer"]["macro"]["durable_on_faults"], 0.75)
        self.assertEqual(paired["rules_no_records"]["macro"]["durable_on_faults"], 0)
        self.assertEqual(report["timeline"]["rules"]["passing_windows"], 12)
        self.assertEqual(report["timeline"]["rules_one_layer"]["passing_windows"], 9)
        leak = report["excluded"]["sibling_mode"]["family"]
        self.assertEqual(leak["room"]["durable_on_faults"], 0)
        for name in ("archive", "ledger", "digest"):
            self.assertEqual(leak[name]["durable_on_faults"], 1)


if __name__ == "__main__":
    unittest.main()
