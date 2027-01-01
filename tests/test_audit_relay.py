"""Business checks for the recorded 27B two-service study."""

import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from scripts.audit_relay import audit
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import parse

RECORDS = Path(__file__).resolve().parents[1] / "studies/relay-v0.11/late-large"


def check_run(data):
    return audit(data["results"], data["ledger"], data["large"])


class RelayOrderEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = {
            key: parse((RECORDS / f"{key}.json").read_bytes())
            for key in ("large", "ledger", "results")
        }
        with (
            patch(
                "upkeepbench.relay.runtime.Runtime.batch", side_effect=AssertionError
            ),
            patch("upkeepbench.relay.protocol.apply", side_effect=AssertionError),
            patch("upkeepbench.relay.score._day", side_effect=AssertionError),
        ):
            cls.check = check_run(cls.bundle)

    def test_coverage_and_receipt_format(self):
        self.assertEqual(self.check["batches"], 205)
        self.assertEqual(self.check["jobs"], 977)
        self.assertEqual(self.check["service_days"], 128)
        self.assertEqual(self.check["transfer_cases"], 64)
        receipts = self.check["receipts"]
        self.assertEqual(set(receipts), set(self.bundle["results"]["log"]))
        for path in receipts.values():
            self.assertEqual(len(path), 2)
            for service in path.values():
                self.assertEqual(set(service), {"1", "30", "75", "100"})
                for day, orders in service.items():
                    for order in orders:
                        self.assertEqual(
                            set(order), {"request", "expected", "outputs", "passed"}
                        )
                        self.assertEqual(len(order["outputs"]), 1 if day == "1" else 2)
                        self.assertEqual(
                            order["passed"],
                            [
                                o == {"value": order["expected"]}
                                for o in order["outputs"]
                            ],
                        )

    def test_reinstalling_the_same_script_keeps_the_new_worker_spacing_error(self):
        order = self.check["receipts"]["p1-0-own"]["width"]["30"][0]
        self.assertEqual(order["request"]["cells"], 8)
        self.assertEqual(order["expected"]["preference"], "satin silver")
        self.assertEqual(order["passed"], [True, False])
        lines = [o["value"]["payload"][0]["lines"] for o in order["outputs"]]
        self.assertEqual(lines, [["Balcony "], ["Balcony"]])

    def test_two_authorizations_after_sync(self):
        slips = [self.check["receipts"][f"p2-{bit}-own"]["flow"] for bit in (0, 1)]
        for orders in slips:
            self.assertEqual(orders["30"][0]["passed"], [True, True])
        for day in ("75", "100"):
            lost, kept = [orders[day][0] for orders in slips]
            self.assertEqual(lost["expected"]["preference"], "large print")
            self.assertEqual(lost["outputs"][0]["value"]["preference"], "postcard")
            self.assertIn("zip_equal", lost["outputs"][1]["detail"])
            self.assertEqual(lost["passed"], [False, False])
            self.assertEqual(kept["passed"], [True, True])

    def test_changed_reply_and_changed_installation_are_rejected(self):
        data = deepcopy(self.bundle)
        data["large"]["rows"][0]["record"]["content"] = "null"
        with self.assertRaisesRegex(ValueError, "/action"):
            check_run(data)
        data = deepcopy(self.bundle)
        data["results"]["log"]["p2-0-own"][3]["settings"]["flow"][0] = "large print"
        with self.assertRaisesRegex(ValueError, "/settings"):
            check_run(data)

    def test_batch_digest_does_not_replace_business_checks(self):
        data = deepcopy(self.bundle)
        batch = next(b for b in data["ledger"] if b["source"]["count"] > 1)
        batch["outputs"][0] = {"error": "skill failed"}
        with self.assertRaisesRegex(ValueError, "batch digest"):
            check_run(data)
        batch["digest"] = hash_value([batch["source"], batch["outputs"]])
        with self.assertRaisesRegex(ValueError, "/failed"):
            check_run(data)

    def test_missing_and_extra_batches_are_rejected(self):
        data = deepcopy(self.bundle)
        batch = data["ledger"].pop()
        with self.assertRaisesRegex(ValueError, "missing Relay batch"):
            check_run(data)
        data["ledger"].extend([batch, batch])
        with self.assertRaisesRegex(ValueError, "duplicate Relay batch"):
            check_run(data)
        spare = deepcopy(batch)
        spare["source"]["inputs"] = "0" * 64
        spare["digest"] = hash_value([spare["source"], spare["outputs"]])
        data["ledger"][-1] = spare
        with self.assertRaisesRegex(ValueError, "batch coverage"):
            check_run(data)

    def test_main_and_transfer_verdicts_are_derived_from_orders(self):
        data = deepcopy(self.bundle)
        day = data["results"]["rows"][0]["services"]["width"]["days"]["1"]
        day["passed"] = not day["passed"]
        with self.assertRaisesRegex(ValueError, "/passed"):
            check_run(data)
        data = deepcopy(self.bundle)
        trial = data["results"]["transfer"]["rows"][0]
        trial["passed"] = not trial["passed"]
        with self.assertRaisesRegex(ValueError, "transfer/.+/passed"):
            check_run(data)

    def test_totals_distinguish_correct_settings_from_passing_services(self):
        data = deepcopy(self.bundle)
        summary = data["results"]["summary"]["own"]["days"]["30"]
        self.assertEqual((summary["settings"], summary["passed"]), (12, 3))
        summary["passed"] = summary["settings"]
        with self.assertRaisesRegex(ValueError, "summary/own/30/passed"):
            check_run(data)


if __name__ == "__main__":
    unittest.main()
