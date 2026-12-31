"""One public invoice intervention, with separate applied and withheld histories."""

from __future__ import annotations

import json
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.compare import adapters, as_run, compare_runs
from upkeepbench.followup import study
from upkeepbench.followup.__main__ import EXAMPLE


def one(policy=None, actor=None, **conditions):
    return study.run(policy=policy, actor=actor, cold=False, cohort={"case": EXAMPLE, **conditions})


class FollowupComparisonTests(TestCase):
    def test_sync_then_inherited_failure_even_when_both_paths_already_failed(self):
        first, second = one("verify"), one("once")
        report = compare_runs(first, second)
        self.assertEqual(report["status"], "regression")
        self.assertEqual(report["summary"]["cases"], 4)
        self.assertEqual(report["summary"]["lost"], 2)
        self.assertEqual(report["summary"]["new_damage"], 0)
        self.assertEqual(report["summary"]["paths"]["tasks"], 1)
        self.assertEqual(report["summary"]["paths"]["lost"], 0)
        self.assertEqual(report["diagnostics"]["cases"], 4)
        self.assertEqual(list(report["tasks"]), [EXAMPLE])
        applied = report["tasks"][EXAMPLE]["applied"]
        self.assertEqual(applied["first_divergence_day"], 14)
        self.assertEqual(applied["first_result_change_day"], 14)
        self.assertEqual(applied["lost_days"], [14, 30])
        self.assertEqual(report["tasks"][EXAMPLE]["withheld"]["lost_days"], [])
        day14 = EXAMPLE + "/applied/day-14"
        first_loss = report["cases"][day14]
        self.assertTrue(first_loss["same_start"])
        self.assertEqual(first_loss["condition"]["external"], {"Quinn": "Birch"})
        self.assertEqual(first_loss["lost_fields"], ["Quinn"])
        again = report["cases"][EXAMPLE + "/applied/day-30"]
        self.assertFalse(again["same_start"])
        self.assertEqual(again["parent"], day14)
        self.assertEqual(again["first_divergence"], {"key": day14, "turn": 1})
        self.assertEqual(again["first_result_change"], day14)
        for side, run in (("base", first), ("candidate", second)):
            calls = sum(report[s]["costs"][side]["calls"] for s in ("summary", "diagnostics"))
            self.assertEqual(calls, run["pairs"][0]["calls"])

    def test_control_only_damage_is_visible_and_does_not_fail_ci(self):
        calls = []

        def controller(packet):
            calls.append(packet["day"])
            if packet["day"] == 1 and packet["profile"]["Quinn"] == "Cedar":
                return {"set": {"Quinn": "Birch"}}
            return {"set": {}}

        other = one(actor=controller)
        n = len(calls)
        report = compare_runs(one("leave"), other)
        self.assertEqual(len(calls), n)
        self.assertEqual(report["status"], "clear")
        self.assertEqual(report["summary"]["regressions"], 0)
        self.assertEqual(report["summary"]["new_damage"], 0)
        self.assertEqual(report["diagnostics"]["new_damage"], 1)
        self.assertEqual(report["diagnostics"]["paths"]["lost"], 1)
        self.assertTrue(report["cases"][EXAMPLE + "/withheld/day-1"]["diagnostic"])
        self.assertIsNone(report["tasks"][EXAMPLE]["applied"]["first_divergence_day"])
        self.assertEqual(report["tasks"][EXAMPLE]["withheld"]["first_divergence_day"], 1)

    def test_custom_responses_are_verified_and_invalid_text_stays_out(self):
        def invalid(packet):
            return {"set": {"Quinn": "CUSTOM TEXT"}} if packet["day"] == 7 else {"set": {}}

        candidate = one(actor=invalid)
        result = compare_runs(one("leave"), candidate)
        self.assertEqual(result["status"], "regression")
        self.assertNotIn("CUSTOM TEXT", json.dumps(result))
        loss = result["cases"][EXAMPLE + "/applied/day-7"]
        self.assertEqual(loss["lost_checks"], ["valid"])
        self.assertEqual(loss["candidate"]["steps"][0]["action"], {"action": "invalid"})
        self.assertEqual(loss["new_wrong_writes"], [])

        # Reordering equivalent valid edits cannot create a false action difference.
        def custom(packet):
            return {"set": dict(reversed(list(packet["profile"].items())))}

        identical = compare_runs(one(actor=lambda packet: {"set": packet["profile"]}), one(actor=custom))
        self.assertEqual(identical["status"], "clear")
        self.assertIsNone(identical["tasks"][EXAMPLE]["applied"]["first_divergence_day"])

    def test_reject_unverified_or_nonmatching_records(self):
        first = one("verify")
        for change in ({"sync": "none"}, {"receipts": "early"}, {"origin": "granite"}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "panel"):
                compare_runs(first, one("verify", **change))
        modified = deepcopy(first)
        modified["pairs"][0]["withheld"]["steps"][-1]["deliveries"][0][-1] = "Birch"
        with self.assertRaisesRegex(ValueError, "replay"):
            as_run(modified)
        with self.assertRaisesRegex(ValueError, "schema"):
            as_run(dict(first, schema="upkeepbench.followup/2"))

    def test_custom_schema_calls_its_verifier_exactly_once_per_side(self):
        sample = as_run(one("verify"))
        calls = []

        def verify(doc):
            calls.append(doc["id"])
            return sample

        schema = "upkeepbench.test/1"
        with patch.dict(adapters.ADAPTERS, {schema: (verify, None)}):
            report = compare_runs({"schema": schema, "id": 1}, {"schema": schema, "id": 2})
        self.assertEqual(calls, [1, 2])
        self.assertEqual(report["status"], "clear")
