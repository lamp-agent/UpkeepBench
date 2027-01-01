"""Check the viewer's service-day routes against the recorded installations."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from scripts import audit_relay, relay_27b, relay_receipts
from upkeepbench.relay import archive


class ReceiptBook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        first = archive.read(archive.ROOT / "results.json")
        added, _ = relay_27b.load(relay_27b.ROOT)
        cls.models = {**first["models"], "large": added["results"]}
        with (
            patch("upkeepbench.relay.protocol.apply", side_effect=AssertionError),
            patch("upkeepbench.relay.score.grade", side_effect=AssertionError),
            patch(
                "upkeepbench.relay.runtime.Runtime.batch", side_effect=AssertionError
            ),
        ):
            later = audit_relay.audit(added["results"], added["ledger"], added["large"])
            cls.book = relay_receipts.pack(cls.models, later["receipts"])

    def test_all_controllers_have_an_order_list_for_each_service_day(self):
        blocks = self.book["blocks"]
        routes = self.book["routes"]
        self.assertEqual(set(routes), set(self.models))
        used, counts = set(), [0, 0, 0]
        for label, paths in routes.items():
            self.assertEqual(set(paths), set(self.models[label]["log"]))
            for path in paths.values():
                self.assertEqual(len(path), 2)
                for service in path.values():
                    self.assertEqual(set(service), {"1", "30", "75", "100"})
                    for slot in service.values():
                        used.add(slot)
                        counts[0] += 1
                        counts[1] += len(blocks[slot])
                        counts[2] += sum(len(o["outputs"]) for o in blocks[slot])
        self.assertEqual(used, set(range(len(blocks))))
        self.assertEqual(counts, [1152, 7200, 12600])

    def test_displayed_failures_and_version_counts_are_checked(self):
        slot = self.book["routes"]["large"]["p1-0-own"]["width"]["30"]
        row = next(
            row
            for row in self.models["large"]["rows"]
            if (row["id"], row["bit"], row["arm"]) == ("p1", 0, "own")
        )
        verdict = row["services"]["width"]["days"]["30"]
        orders = deepcopy(self.book["blocks"][slot])
        self.assertEqual(orders[0]["passed"], [True, False])
        orders[0]["outputs"][1] = orders[0]["outputs"][0]
        with self.assertRaisesRegex(ValueError, "verdict changed"):
            relay_receipts._verify(orders, "width", "30", verdict)
        orders[0]["passed"][1] = True
        with self.assertRaisesRegex(ValueError, "service verdict"):
            relay_receipts._verify(orders, "width", "30", verdict)
        orders[0]["outputs"].pop()
        with self.assertRaisesRegex(ValueError, "versions"):
            relay_receipts._verify(orders, "width", "30", verdict)

    def test_preparation_is_shared_but_later_conditions_can_diverge(self):
        routes = self.book["routes"]["large"]
        own, erased = (routes[f"p2-0-{arm}"]["flow"] for arm in ("own", "erased"))
        self.assertEqual(own["1"], erased["1"])
        self.assertNotEqual(own["30"], erased["30"])
        before = self.book["blocks"][own["30"]]
        self.assertTrue(all(all(o["passed"]) for o in before))
        self.assertFalse(
            all(all(o["passed"]) for o in self.book["blocks"][erased["30"]])
        )


if __name__ == "__main__":
    unittest.main()
