import unittest

from upkeepbench.audit import audit
from upkeepbench.suite import catalogue


class AuditTests(unittest.TestCase):
    def test_enumeration_covers_all_faults(self):
        for seed in (0, 42, 79):
            result = audit(seed)
            expected = sum(bool(case.reference) for case in catalogue(seed).values())
            self.assertEqual(result["episodes"], expected)
            self.assertEqual(sum(result[k] for k in ("all_durable", "mixed", "none_durable")),
                             expected)
            self.assertGreater(result["mixed"], 0)
            self.assertGreater(result["none_durable"], 0)
            self.assertLessEqual(result["all_durable"], result["first_durable"])
            self.assertLessEqual(result["first_durable"], expected - result["none_durable"])
            self.assertTrue(all(0 <= r["durable_solutions"] <= r["solutions"]
                                for r in result["cases"]))
