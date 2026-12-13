from copy import deepcopy
import unittest

from upkeepbench.methods.comparisons import analyze, contrast


def workflow(model, name, success):
    return dict(policy=model, family=name, seed=307,
                paths=[dict(approved=approval, loss=loss, strict=definition in success,
                            error="" if definition in success else "failed gate")
                       for definition, (approval, loss) in enumerate(
                           [(True, False), (True, True), (False, False), (False, True)])])


class PairedTests(unittest.TestCase):
    def setUp(self):
        self.rows = [workflow("m", "a", [0]), workflow("m", "b", [1, 2]),
                     workflow("m-whole", "a", [0]), workflow("m-whole", "b", [2]),
                     workflow("m-selective", "a", [1, 0, 3]), workflow("m-selective", "b", [2])]
        self.rows[-1]["paths"].reverse()

    def test_workflow_is_the_sampling_unit(self):
        data = analyze(self.rows, ["m"])["m"]
        comparison = data["system"]
        self.assertEqual([comparison[k] for k in ("improved", "worsened", "both", "neither")],
                         [2, 1, 2, 3])
        self.assertEqual(comparison["delta"], 1 / 8)
        self.assertEqual(comparison["leave_one_out"], {"a": -0.25, "b": 0.5})
        self.assertEqual(data["scope"]["ties"], 1)
        self.assertEqual(data["scope"]["positive"], 1)
        self.assertEqual(data["scope"]["negative"], 0)

    def test_unmatched_or_duplicate_workflows_and_branches(self):
        for subset in (self.rows[1:], self.rows + self.rows[:1]):
            with self.assertRaises(ValueError):
                contrast(subset, "m", "m-selective")
        bad = deepcopy(self.rows)
        bad[0]["paths"][1] = bad[0]["paths"][2]
        with self.assertRaises(ValueError):
            analyze(bad, ["m"])
        bad = deepcopy(self.rows)
        bad[2] = workflow("m-whole", "a", [])
        with self.assertRaisesRegex(ValueError, "sham"):
            analyze(bad, ["m"])
