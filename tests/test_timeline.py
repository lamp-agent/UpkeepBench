"""Check ordering, carry-over and delayed damage under the timeline protocol."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from upkeepbench.timeline import DAYS, simulate


class TimelineTests(unittest.TestCase):
    def test_reference_roundtrip(self):
        for seed in (0, 42, 511):
            ref = simulate(seed, [], "reference")
            self.assertTrue(ref["all_windows"])
            self.assertEqual(ref["changes"], 7)
            actions = ref["actions"]
            for index, action in enumerate(actions):
                prompt = simulate(seed, actions[:index])["next"]
                self.assertEqual(prompt["id"], action["id"])
                self.assertEqual(prompt["day"], DAYS[index])
                self.assertFalse({"expected", "restore", "announced", "windows"} & prompt.keys())
                self.assertFalse(any(int(x.split(".")[0][4:]) > DAYS[index] for x in prompt["records"]))
            self.assertEqual(simulate(seed, actions), {**ref, "policy": "candidate"})

    def test_lost_updates_are_visible(self):
        self.assertEqual(simulate(42, [], "noop")["passing_windows"], 3)
        self.assertEqual(simulate(42, [], "announced")["passing_windows"], 5)
        log = simulate(42, [], "reference")["actions"]
        self.assertFalse(log[DAYS.index(5)]["patch"])
        for day in (7, 12, 17, 21, 23):
            self.assertTrue(log[DAYS.index(day)]["patch"])
        self.assertFalse(log[-1]["patch"])

    def test_damage_persists_without_repair(self):
        seed = 21
        log = []
        for i, day in enumerate(DAYS):
            prompt = simulate(seed, log)["next"]
            patch = {}
            if i == 0:
                patch["binding.backup"] = prompt["settings"]["binding"]["desk"]
            log.append({"id": prompt["id"], "patch": patch})
        report = simulate(seed, log)
        self.assertEqual(report["backup_failures"], len(DAYS))
        self.assertEqual(report["unnecessary_windows"], 1)

    def test_reject_invalid_or_stale_history(self):
        actions = simulate(0, [], "reference")["actions"]
        with self.assertRaises(ValueError):
            simulate(42, actions)
        with self.assertRaises(ValueError):
            simulate(0, [actions[0], actions[0]])
        with self.assertRaises(ValueError):
            simulate(0, [{**actions[0], "patch": {"invalid": "invalid"}}])
        with self.assertRaises(ValueError):
            simulate(0, actions + [actions[-1]])
        with self.assertRaises(ValueError):
            simulate(0, [dict(actions[0], patch={"memory.desk": "new person"})])

    def test_cli_rebuild_from_log(self):
        def call(mode, log):
            return subprocess.run([sys.executable, "-B", "-m", "upkeepbench.timeline",
                                   mode, str(log)], capture_output=True, text=True, timeout=20)
        with TemporaryDirectory() as root:
            log = Path(root) / "log.jsonl"
            self.assertEqual(json.loads(call("step", log).stdout)["day"], 1)
            self.assertNotEqual(call("score", log).returncode, 0)
            actions = simulate(42, [], "reference")["actions"]
            log.write_text("".join(json.dumps(r) + "\n" for r in actions), encoding="utf-8")
            self.assertTrue(json.loads(call("score", log).stdout)["all_windows"])
            self.assertNotEqual(call("step", log).returncode, 0)
