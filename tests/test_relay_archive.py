"""Regression checks on the public Relay preview, with no candidate execution."""

from unittest import TestCase
from unittest.mock import patch

from upkeepbench.relay import archive, study, transfer
from upkeepbench.relay.runtime import Runtime


class RelayPreviewTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with patch("upkeepbench.relay.runtime.run_pinned", side_effect=AssertionError("unexpected worker")):
            cls.report = archive.check()
        cls.models = cls.report["models"]
        cls.ledger = archive.read(archive.ROOT / "ledger.json")

    def test_missing_candidate_is_disclosed_without_a_score(self):
        self.assertIn("large", study.frozen()["models"])
        self.assertTrue(self.report["unavailable"]["large"])
        self.assertNotIn("large", self.models)
        self.assertNotIn("large", self.ledger["routes"])
        self.assertIsNone(self.models["pilot"]["usage"])
        self.assertGreater(self.models["granite"]["usage"]["completion_tokens"], 0)
        self.assertEqual(self.models["granite"]["diagnostics"]["valid_handoffs"], 0)

    def test_tampered_prompt_stops_before_grading(self):
        log = archive.read(archive.ROOT / "pilot.json")
        log["rows"][0]["request"] = "0" * 64
        rows = [self.ledger["entries"][i] for i in self.ledger["routes"]["pilot"]]
        with self.assertRaisesRegex(ValueError, "missing or altered response"):
            study.replay("pilot", log, Runtime(records=rows), study.frozen())

    def test_ledger_routes_reject_boolean_negative_and_oversized_indices(self):
        for index in (True, -1, len(self.ledger["entries"])):
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "invalid ledger index"):
                routes = {**self.ledger["routes"], "preflight": [index]}
                archive.rebuild({}, {}, {**self.ledger, "routes": routes})

    def test_shared_input_cannot_have_conflicting_results(self):
        groups = {name: [] for name in archive.NAMES}
        record = self.ledger["entries"][0]
        groups["preflight"] = [record]
        groups["pilot"] = [{**record, "outputs": []}]
        with self.assertRaisesRegex(ValueError, "incompatible worker outcomes"):
            archive._ledger(groups)

    def test_conflicting_histories_share_one_erased_decision(self):
        for name, result in self.models.items():
            with self.subTest(name=name):
                self.assertEqual(len(result["per_pair"]), 4)
                for pair in result["per_pair"]:
                    self.assertLessEqual(pair["erased"], 1)
                    if name == "reference":
                        self.assertEqual((pair["own"], pair["erased"]), (2, 1))
                    left, right = (result["log"][f"{pair['id']}-{bit}-erased"] for bit in (0, 1))
                    self.assertEqual(left[2:], right[2:])

    def test_visible_first_order_is_separate_from_repeated_and_new_orders(self):
        quick = self.models["quick"]
        for date in ("30", "75"):
            day = quick["summary"]["own"]["days"][date]
            orders = quick["diagnostics"]["owner_orders"][date]["own"]
            self.assertEqual((day["live"], day["passed"]), (16, 0))
            self.assertEqual(orders["classic_total"], 16)
            self.assertEqual(orders["unseen_order_jobs"], 104)
            self.assertLess(orders["unseen_order_passed"], orders["unseen_order_jobs"])
            self.assertEqual(
                orders["classic_passed"] + orders["unseen_order_passed"], day["owner_hidden_passed"]
            )

    def test_new_job_shapes_distinguish_script_and_setting_failures(self):
        self.assertEqual(transfer.manifest(), self.report["preflight"]["transfer"]["workload"])
        for label, expected in (("quick", (0, 16, 0, 16)), ("bundle", (8, 8, 16, 16))):
            diagnostic = self.models[label]["transfer"]
            self.assertEqual(diagnostic["total"], 16)
            self.assertEqual(tuple(diagnostic["service_passes"][arm] for arm in transfer.ARMS), expected)
