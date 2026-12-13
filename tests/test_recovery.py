from copy import deepcopy
from unittest.mock import patch
import unittest

from examples.recovery_notes import decide
from upkeepbench import recovery
from upkeepbench.lab.catalog import build


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = {k: ep for k, ep in build(42).items() if ep.family == "personal_reading"}

    def test_twins_differ_only_by_confirmation_and_latent_goals(self):
        for family in {v.family for v in build(42).values()}:
            names, a = recovery.schedule(42, family, False)
            _, b = recovery.schedule(42, family, True)
            self.assertEqual(len(a), 16)
            self.assertEqual(a[-1].day, 90)
            self.assertEqual([x.overwrite for x in a], [x.overwrite for x in b])
            self.assertEqual([x.day for x, y in zip(a, b) if x.event != y.event], [11])
            self.assertNotEqual(a[5].wanted, b[5].wanted)
            self.assertEqual(a[-1].wanted, names[0])

    def test_cold_restart_and_log_replay(self):
        seen = []
        def adapter(cmd, obs, timeout):
            self.assertNotIn("wanted", obs)
            self.assertNotIn("cancelled", obs)
            seen.append(deepcopy(obs))
            return decide(obs)
        with patch.object(recovery, "build", return_value=self.panel), (
                patch.object(recovery, "invoke", side_effect=adapter)):
            result = recovery.evaluate(cmd=["mock"])
            self.assertEqual(result["summary"]["served"], 32)
            self.assertGreater(result["summary"]["rescued"], 0)
            self.assertEqual(seen[0]["note"], "")
            self.assertEqual(seen[16]["note"], "")
            self.assertTrue(seen[2]["note"])
            self.assertEqual(len(seen[2]["installed"]), 3)
            self.assertEqual(len(set(seen[2]["installed"].values())), 2)
            self.assertEqual(result, recovery.evaluate(actions=result["actions"]))
            tampered = deepcopy(result["actions"])
            tampered[0]["action"]["note"] = "unexpected"
            with self.assertRaises(ValueError):
                recovery.evaluate(actions=tampered)
            with self.assertRaises(ValueError):
                recovery.evaluate(actions=[])
            with self.assertRaises(ValueError):
                recovery.evaluate(actions=result["actions"] * 2)

    def test_disabled_actions_and_invalid_notes(self):
        with patch.object(recovery, "build", return_value=self.panel):
            hold = recovery.evaluate(policy="hold")
            self.assertLess(hold["summary"]["served"], 32)
            self.assertEqual(hold["summary"]["rescued"], 0)
            with patch.object(recovery, "invoke", return_value={"restore": "hold", "note": "x" * 241}):
                invalid = recovery.evaluate(cmd=["mock"])
            self.assertEqual(invalid["summary"]["invalid"], 32)
            self.assertEqual(invalid["summary"]["served"], 0)
