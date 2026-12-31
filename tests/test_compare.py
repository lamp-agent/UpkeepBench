"""Regressions remain visible even when aggregate pass counts agree."""

from __future__ import annotations

import json
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from upkeepbench.compare import Case, Run, Step, as_run, compare_runs, pair_runs
from upkeepbench.compare.__main__ import main
from upkeepbench.memory import reference, study
from upkeepbench.memory.clarify import archive as clarify
from upkeepbench.memory.variation import archive as variation
from upkeepbench.memory.variation import cross


def sample():
    row = Case(
        "task",
        "open",
        (Step("packet", {"action": "keep"}),),
        {"passed": True, "valid": True},
        {"calls": 1},
        before={"peer": "A"},
        after={"peer": "A"},
        target={"peer": "A"},
    )
    return Run("study", "v1", {"limit": 1}, {"order": "AB"}, {"store": "abc"}, {"id": "a"}, (row,))


class PairTests(TestCase):
    def test_conditions_need_more_than_a_matching_version(self):
        run = sample()
        for update in (
            {"budget": {"limit": True}},
            {"panel": {"order": "BA"}},
            {"environment": {"store": "def"}},
            {"protocol": "v2"},
            {"study": "other"},
            {"budget": {}},
        ):
            with self.subTest(**update), self.assertRaises(ValueError):
                pair_runs(run, replace(run, **update))
        result = pair_runs(run, replace(run, actor={"id": "b"}))
        self.assertEqual(result["status"], "clear")
        self.assertEqual(result["actors"]["candidate"]["id"], "b")

    def test_every_row_must_match(self):
        run = sample()
        row = run.cases[0]
        for cases in (
            (),
            (row, row),
            (replace(row, key="another"),),
            (replace(row, condition={"peer": "another"}),),
            (replace(row, committed=False),),
            (replace(row, target={"peer": "B"}),),
            (replace(row, before={"peer": "B"}),),
            (replace(row, costs={"calls": False}),),
            (replace(row, checks={"passed": 1, "valid": True}),),
            (replace(row, checks={"passed": True}),),
            (replace(row, parent="missing"),),
            (replace(row, parent="task"),),
        ):
            with self.subTest(cases=cases), self.assertRaises(ValueError):
                pair_runs(run, replace(run, cases=cases))

    def test_observation_cannot_diverge_before_a_choice(self):
        run = sample()
        row = run.cases[0]
        for steps in (
            (Step("other", {"action": "keep"}),),
            (*row.steps, Step("extra", {"action": "keep"})),
        ):
            with self.assertRaises(ValueError):
                pair_runs(run, replace(run, cases=(replace(row, steps=steps),)))
        a = replace(row, steps=(*row.steps, Step("unchanged", {"action": "end"})))
        b = replace(row, steps=(*row.steps, Step("other", {"action": "end"})))
        with self.assertRaisesRegex(ValueError, "observation"):
            pair_runs(replace(run, cases=(a,)), replace(run, cases=(b,)))

    def test_later_harm_points_back_to_a_decision_even_when_rows_are_reordered(self):
        run = sample()
        row = run.cases[0]
        base = replace(row, steps=(*row.steps, Step("review", {"save": "a"})))
        other = replace(row, steps=(*row.steps, Step("review", {"save": "b"})))
        follow = replace(row, parent=row.key, key="again", group="return")
        loss = replace(follow, steps=(Step("changed", {"action": "replace"}),), after={"peer": "B"})
        result = pair_runs(replace(run, cases=(follow, base)), replace(run, cases=(other, loss)))
        self.assertEqual(result["status"], "regression")
        self.assertEqual(result["summary"]["lost"], 0)
        self.assertEqual(result["summary"]["new_damage"], 1)
        self.assertIsNone(result["cases"]["task"]["first_result_change"])
        later = result["cases"]["again"]
        self.assertEqual(later["first_divergence"], {"key": "task", "turn": 2})
        self.assertEqual(later["first_result_change"], "again")
        self.assertFalse(later["same_start"])
        self.assertFalse(later["same_requests"])
        self.assertEqual(later["lost_fields"], ["peer"])
        self.assertEqual(later["new_wrong_writes"], ["peer"])

    def test_a_wrong_write_is_distinct_from_damaging_a_healthy_setting(self):
        run = sample()
        row = replace(run.cases[0], before={"peer": "B"}, after={"peer": "B"}, checks={"passed": False})
        other = replace(row, steps=(Step("packet", {"action": "replace"}),), after={"peer": "C"})
        result = pair_runs(replace(run, cases=(row,)), replace(run, cases=(other,)))
        self.assertEqual(result["summary"]["new_wrong_writes"], 1)
        self.assertEqual(result["summary"]["new_damage"], 0)
        self.assertEqual(result["summary"]["regressions"], 1)

    def test_control_losses_and_costs_are_separate(self):
        run = sample()
        row = run.cases[0]
        control = replace(row, key="control", group="mirror", committed=False)
        other = replace(control, checks={"passed": False, "valid": True}, after={"peer": "C"})
        expensive = replace(row, costs={"calls": 2})
        result = pair_runs(replace(run, cases=(row, control)), replace(run, cases=(expensive, other)))
        self.assertEqual(result["status"], "clear")
        self.assertEqual(result["summary"]["cases"], 1)
        self.assertEqual(result["summary"]["costs"]["delta"]["calls"], 1)
        self.assertEqual(result["diagnostics"]["lost"], 1)
        self.assertEqual(result["diagnostics"]["new_damage"], 0)


class MemoryRunTests(TestCase):
    @classmethod
    def setUpClass(cls):
        rows = study.select("invoices")
        cls.base = study.run(rows, reference.Simulator(), policy="hold")
        cls.other = study.run(rows, reference.Simulator(), policy="remember")

    def test_same_pass_counts_hide_opposite_changes(self):
        result = compare_runs(self.base, self.other)
        self.assertEqual(result["status"], "regression")
        self.assertEqual(result["summary"]["cases"], 126)
        self.assertEqual(result["diagnostics"]["cases"], 6)
        opening = result["groups"]["opening"]
        self.assertEqual((opening["both"], opening["lost"], opening["gained"]), (2, 2, 2))
        self.assertEqual(result["summary"]["lost"], 38)
        self.assertEqual(result["summary"]["gained"], 38)
        self.assertEqual(result["summary"]["regressions"], 42)
        self.assertEqual(result["summary"]["new_damage"], 2)
        self.assertEqual(result["summary"]["changed_starts"], 80)
        self.assertIsNone(result["summary"]["costs"]["base"]["completion_tokens"])
        once = result["cases"]["invoices-once"]
        self.assertEqual(once["new_damage"], ["primary"])
        self.assertEqual(once["condition"]["people"]["primary"], "Quinn")
        self.assertEqual(once["candidate"]["after"]["primary"], "Birch")
        self.assertTrue(once["same_start"])
        later = result["cases"]["invoices-once-after-1-intact-retained"]
        self.assertFalse(later["same_start"])
        self.assertEqual(later["new_damage"], [])
        self.assertEqual(later["first_divergence"]["key"], "invoices-once")
        self.assertEqual(later["first_result_change"], "invoices-once")
        self.assertEqual(later["candidate"]["before"]["peer"], "Willow")

    def test_replay_the_outcomes_and_check_conditions(self):
        tampered = deepcopy(self.base)
        tampered["results"]["opening"]["passed"] += 1
        with self.assertRaisesRegex(ValueError, "score"):
            as_run(tampered)
        altered = deepcopy(self.base)
        altered["records"]["invoices-standing"]["invoices-standing"][0]["request"] = "different"
        with self.assertRaisesRegex(ValueError, "responses"):
            as_run(altered)
        with self.assertRaisesRegex(ValueError, "environment"):
            compare_runs(self.base, dict(self.base, storage_mode="recorded"))
        with self.assertRaisesRegex(ValueError, "panel"):
            summaries = study.run(study.select("summaries"), reference.Simulator(), policy="hold")
            compare_runs(self.base, summaries)

    def test_note_does_not_appear_in_the_report(self):
        repair = study.run(study.select("invoices"), reference.Simulator(), policy="repair")
        result = compare_runs(self.base, repair)
        text = json.dumps(result)
        self.assertIn("note_digest", text)
        self.assertNotIn("prior", text)
        self.assertNotIn("content", text)
        self.assertGreater(result["summary"]["costs"]["delta"]["reviews"], 0)

    def test_cli_status_and_outputs(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            paths = [Path(tmp) / (name + ".json") for name in ("base", "other", "out", "failed")]
            first, other, out, missing = paths
            first.write_text(json.dumps(self.base), encoding="utf8")
            other.write_text(json.dumps(self.other), encoding="utf8")
            self.assertEqual(main([str(first), str(first)]), 0)
            args = [str(first), str(other), "--out", str(out)]
            self.assertEqual(main(args), 1)
            saved = out.read_bytes()
            self.assertEqual(json.loads(saved)["status"], "regression")
            self.assertEqual(main(args), 2)
            self.assertEqual(out.read_bytes(), saved)
            other.write_text('{"a":0,"a":0}', encoding="utf8")
            self.assertEqual(main([str(first), str(other), "--out", str(missing)]), 2)
            self.assertFalse(missing.exists())


class BatchTests(TestCase):
    def test_clarification_can_change_later_packets_within_a_single_decision(self):
        first, last = (clarify.run(policy=p) for p in ("wait_first", "pause"))
        result = compare_runs(first, last)
        self.assertEqual(result["study"], "clarify")
        self.assertEqual(result["summary"]["cases"], 432)
        self.assertEqual(result["summary"]["lost"], 414)
        self.assertEqual(result["summary"]["costs"]["delta"]["asks"], -108)
        self.assertEqual(result["summary"]["costs"]["delta"]["waits"], -72)
        delayed = result["cases"]["invoices-0000-before-first"]
        self.assertTrue(delayed["same_start"])
        self.assertFalse(delayed["same_requests"])
        self.assertEqual(delayed["first_divergence"]["turn"], 1)

    def test_wordings_and_repeats_are_never_matched_to_each_other(self):
        pair = as_run(variation.run(policy="wait_first"))
        speakers = as_run(variation.run(policy="wait_first", experiment=cross))
        with self.assertRaisesRegex(ValueError, "study"):
            pair_runs(pair, speakers)
        for run, size, group_count in ((pair, 864, 4), (speakers, 576, 8)):
            comparison = pair_runs(run, replace(run, cases=tuple(reversed(run.cases))))
            self.assertEqual(comparison["status"], "clear")
            self.assertEqual(comparison["summary"]["cases"], size)
            self.assertEqual(len(comparison["groups"]), group_count)
            for row in comparison["cases"].values():
                self.assertIsNone(row["first_divergence"])
                self.assertIsNone(row["first_result_change"])
                self.assertTrue(row["same_start"])
                self.assertEqual(row["lost_checks"], [])
        self.assertEqual(comparison["groups"]["repeat/00"]["cases"], 72)
