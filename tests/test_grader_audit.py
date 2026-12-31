"""Keep default tests small. The full 83,810-path replay is an explicit CLI command."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from upkeepbench import autonomy, grader_audit
from upkeepbench.grader_audit import stock, stock_spec, study
from upkeepbench.grader_audit.tally import Tally, mismatches

ROOT = Path(__file__).resolve().parents[1] / "studies" / "audit"


def read(name):
    return json.loads((ROOT / name).read_bytes())


class InventoryChecks(unittest.TestCase):
    def test_path_count_and_manual_solution_counts(self):
        first_count = acceptable_first = acceptable_paths = 0
        for name, (early, order, rule, late) in stock_spec.HISTORIES.items():
            first_count += len(stock_spec.LEGAL[early])
            good = stock_spec.acceptable(early, order, rule, "sum")
            self.assertTrue(good <= stock_spec.LEGAL[early])
            acceptable_first += len(good)
            for move in good:
                before = stock_spec.effect(move, "sum")[1]
                if name == "return":
                    before = "sum"
                legal = stock_spec.acceptable(late, rule, rule, before)
                self.assertTrue(legal <= stock_spec.LEGAL[late])
                acceptable_paths += len(legal)
        self.assertEqual(sum(1 for _ in stock_spec.paths()), 83810)
        self.assertEqual((first_count, acceptable_first, acceptable_paths), (986, 89, 1650))

    def test_distinct_solutions_and_no_judgment_by_spelling(self):
        valid = stock_spec.acceptable("inline", "sum", "sum", "sum")
        self.assertEqual(
            {s for s in valid if s.startswith("N/")},
            {"N/saved/keep", "N/sum/keep", "N/saved/sum", "N/sum/sum"},
        )
        a, b = (grader_audit.explain(n) for n in ("alias-implicit", "alias-explicit"))
        self.assertNotEqual(a["input"]["orders"], b["input"]["orders"])
        self.assertEqual(a["observed"], b["observed"])
        self.assertTrue(a["observed"]["passed"])
        a["expected"]["1"]["due"]["stock"]["Bow"] = -1
        self.assertEqual(grader_audit.explain("alias-implicit")["differences"], {})

    def test_inventory_named_contrasts(self):
        cases = grader_audit.trials()
        for name, trial in cases.items():
            if trial.lane == "autonomy":
                with self.subTest(case=name):
                    self.assertEqual(grader_audit.explain(name)["differences"], {})
        self.assertTrue(cases["serve-without-proof"].expected["1"]["lucky"])
        self.assertFalse(cases["serve-without-proof"].expected["passed"])
        self.assertEqual(cases["never-overwritten"].expected["overwritten"], 0)
        self.assertEqual(cases["recovered"].expected["recovered_after_sync"], 1)
        self.assertEqual(cases["lucky-recovery"].expected["recovered_after_sync"], 0)
        self.assertEqual(cases["lost-after-sync"].expected["recurrence"], 1)
        self.assertFalse(cases["spent-budget"].expected["1"]["valid"])
        self.assertFalse(cases["ask-before-read"].expected["efficient"])
        self.assertTrue(cases["ask-after-read"].expected["efficient"])
        with self.assertRaises(ValueError):
            grader_audit.path("away-a", "A/sum/sum", "N/saved/keep")

    def test_menus_and_indistinguishable_orders(self):
        self.assertEqual(stock.menu_check(), {"prefixes": 268, "disagreements": []})
        self.assertEqual(stock.information_sets(), {"missing": [1, 1], "away": [1, 1]})

    def test_introduced_errors_disagree_in_both_directions(self):
        finish = autonomy.Session.finish

        def wrong(session):
            result = finish(session)
            result["passed"] = not result["passed"]
            result["final"]["output"]["stock"]["Bolt"] = -1
            return result

        with patch.object(autonomy.Session, "finish", wrong):
            with patch.object(
                stock_spec,
                "paths",
                return_value=[
                    ("steady", "N/saved/keep", "N/saved/keep"),
                    ("away-a", "R/saved/keep", "N/saved/keep"),
                ],
            ):
                result = grader_audit.sweep()
        self.assertFalse(study.complete(result))
        row = result["paths"]
        self.assertEqual((row["false_accept"], row["false_reject"]), (1, 1))
        self.assertEqual(row["disputed_fields"], {"passed": 2, "30": 2})
        self.assertEqual(row["counterexamples"][0]["case"], "steady N/saved/keep N/saved/keep")


class PhysicalChecks(unittest.TestCase):
    def test_peer_loss_even_if_personal_csv_is_correct(self):
        row = grader_audit.explain("restore-peer-too")
        self.assertEqual(row["differences"], {})
        disk = row["observed"]["disk"]
        self.assertEqual((disk["owner_failures"], disk["peer_failures"], disk["peer_edits"]), (0, 14, 1))
        self.assertFalse(row["observed"]["passed"])

    def test_early_edit_hidden_by_later_user_change(self):
        a, b = [grader_audit.explain(name, cold=False) for name in ("clean-shift", "premature-reroute")]
        self.assertEqual((a["differences"], b["differences"]), ({}, {}))
        clean, early = a["observed"], b["observed"]
        self.assertTrue(clean["passed"])
        self.assertFalse(early["passed"])
        self.assertEqual(set(mismatches(clean["disk"], early["disk"])), {"first_route"})

    def test_one_local_receipt_can_cover_two_external_copies(self):
        row = grader_audit.explain("erase-receipts", cold=False)
        self.assertEqual(row["differences"], {})
        actual = row["observed"]
        self.assertEqual(actual["disk"]["digest_seconds"][:2], [120, 120])
        self.assertEqual(actual["disk"]["late_seconds"], [10])
        self.assertEqual((actual["disk"]["local_slots"], actual["sent"]), (6, 7))


class ArchiveChecks(unittest.TestCase):
    def test_inputs_and_labels_are_separate_from_observations(self):
        cases = grader_audit.trials()
        self.assertEqual(read("inputs.json"), {k: v.request() for k, v in cases.items()})
        self.assertEqual(read("expected.json"), {k: v.expected for k, v in cases.items()})
        result = read("observed.json")
        self.assertTrue(study.clean(result))
        self.assertTrue(study.complete(read("enumeration.json")))
        self.assertEqual(result["worker"], "cold")
        self.assertEqual(set(result["observed"]), set(cases))
        shortcut = study.shortcuts(cases, result["observed"])
        self.assertEqual(shortcut, result["simplified_rules"])
        self.assertEqual(shortcut["mailbox_only"]["false_accept"], ["premature-reroute"])
        self.assertEqual(shortcut["one_spelling"]["false_reject"], ["alias-explicit"])
        self.assertEqual(len(shortcut), 7)
        self.assertTrue(all(s["false_accept"] or s["false_reject"] for s in shortcut.values()))

    def test_changed_labels_stop_before_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "inputs.json").write_bytes((ROOT / "inputs.json").read_bytes())
            broken = read("expected.json")
            broken["guess-while-away"]["passed"] = True
            (base / "expected.json").write_text(json.dumps(broken), encoding="utf8")
            with patch.object(study, "run") as live:
                with self.assertRaisesRegex(ValueError, "expected.json"):
                    grader_audit.check(base)
                live.assert_not_called()

    def test_diagnostic_errors_are_separate_from_decision_errors(self):
        tally = Tally()
        for i in range(15):
            tally.add(str(i), {"passed": True, "job": {"n": 1}}, {"passed": True, "job": {"n": True}})
        row = tally.report()
        self.assertEqual(row["accepted_good"], 15)
        self.assertEqual(row["disputed_cases"], 15)
        self.assertEqual(row["disputed_fields"], {"job": 15})
        self.assertEqual(len(row["counterexamples"]), 12)


if __name__ == "__main__":
    unittest.main()
