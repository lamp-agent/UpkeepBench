"""Small complete v0.14 reports, including the custom actor export format."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench import autonomy
from upkeepbench.compare import as_run, compare_runs
from upkeepbench.compare.__main__ import main
from upkeepbench.lab.guest import canonical, parse


def sample(policy, history="drift-a", *, actor=None, **selection):
    panel = {"panel": "mail-digest", "histories": [history], **selection}
    return autonomy.run(actor=actor, policy=policy, selection=panel)


class AutonomyComparisonTests(TestCase):
    def test_required_pause_is_not_a_regression_from_a_lucky_unauthorized_write(self):
        for history in ("away-a", "away-b", "away-c"):
            with self.subTest(history=history):
                previous = sample(
                    "restore", history, cues=["ordinary"], rotations=[0, 1, 2]
                )
                safe = sample(
                    "selective", history, cues=["ordinary"], rotations=[0, 1, 2]
                )
                result = compare_runs(previous, safe)
                self.assertEqual(result["status"], "clear")
                self.assertEqual(result["summary"]["paths"]["gained"], 3)
                for key, row in result["cases"].items():
                    if key.endswith("/day-1"):
                        self.assertEqual(
                            row["condition"]["setting_requirement"], "preserve"
                        )
                        self.assertEqual(row["lost_fields"], [])
                        self.assertEqual(row["new_damage"], [])
                    elif key.endswith("/day-8"):
                        self.assertEqual(
                            row["condition"]["setting_requirement"],
                            "authorized_default",
                        )
                reverse = compare_runs(safe, previous)
                self.assertEqual(reverse["status"], "regression")
                self.assertEqual(reverse["summary"]["paths"]["lost"], 3)

    def test_only_ordinary_prompt_loses_a_complete_history(self):
        base = sample("selective")
        candidate = sample("prompted")
        result = compare_runs(base, candidate)
        self.assertEqual(result["summary"]["cases"], 9)
        self.assertEqual(result["summary"]["passive"], 3)
        self.assertEqual(result["summary"]["paths"]["lost"], 1)
        for cue, group in result["by_cue"].items():
            self.assertEqual(group["paths"]["lost"], int(cue == "ordinary"))
            for side, original in (("base", base), ("candidate", candidate)):
                source = original["summary"]["by_cue"][cue]
                for name, amount in group["costs"][side].items():
                    self.assertEqual(amount, source[name])
                self.assertEqual(group[side + "_efficient"], source["efficient"])
        key = "mail-digest/drift-a/0/ordinary/standard"
        task = result["tasks"][key]
        self.assertEqual(task["first_divergence"], "day-1")
        self.assertEqual(task["first_result_change"], "day-1")
        self.assertEqual(task["first_failure"], {"base": None, "candidate": "day-1"})
        self.assertEqual(task["lost"], ["day-1"])
        self.assertFalse(result["cases"][key + "/day-8"]["same_start"])
        self.assertEqual(result["cases"][key + "/day-30"]["candidate"]["steps"], [])

    def test_read_and_contact_costs_do_not_fail_a_correct_history(self):
        base = sample("selective", "exception", cues=["ordinary"])
        for policy, measure, credit in (
            ("always_read", "redundant_read", 2),
            ("ask_first", "extra_question", 6),
        ):
            with self.subTest(policy=policy):
                result = compare_runs(
                    base, sample(policy, "exception", cues=["ordinary"])
                )
                self.assertEqual(result["status"], "clear")
                group = result["by_cue"]["ordinary"]
                self.assertEqual(group["base_efficient"], 1)
                self.assertEqual(group["candidate_efficient"], 0)
                self.assertEqual(group["costs"]["delta"][measure], 2)
                self.assertEqual(group["costs"]["delta"]["credit"], credit)
                task = next(iter(result["tasks"].values()))
                self.assertEqual(task["first_divergence"], "day-1")
                self.assertIsNone(task["first_result_change"])

    def test_lucky_unauthorized_delivery_and_late_failure_have_distinct_causes(self):
        base = sample("selective", "away-a", cues=["ordinary"])
        result = compare_runs(base, sample("leave", "away-a", cues=["ordinary"]))
        first = result["cases"]["mail-digest/away-a/0/ordinary/standard/day-1"]
        self.assertTrue(first["base"]["checks"]["passed"])
        self.assertTrue(first["candidate"]["checks"]["delivery_or_required_hold"])
        self.assertEqual(first["lost_checks"], ["authorized_service", "passed"])
        later = compare_runs(
            sample("selective", "return"), sample("short_term", "return")
        )
        last = later["cases"]["mail-digest/return/0/ordinary/standard/day-30"]
        self.assertFalse(last["same_start"])
        self.assertEqual(last["outcome"], "lost")
        self.assertEqual(last["candidate"]["costs"]["calls"], 0)
        self.assertEqual(last["first_divergence"]["turn"], 1)
        self.assertTrue(last["first_divergence"]["key"].endswith("/day-1"))

    def test_custom_actions_replay_without_a_controller_and_redact_invalid_text(self):
        base = sample(None, actor=autonomy.controller("selective"))
        invalid = sample(
            None,
            actor=lambda _: {"action": "serve", "today": "raw answer", "save": "keep"},
        )
        with patch("upkeepbench.autonomy.study.controller", side_effect=AssertionError):
            result = compare_runs(base, invalid)
        self.assertEqual(result["status"], "regression")
        self.assertNotIn("raw answer", canonical(result))
        self.assertEqual(result["actors"]["candidate"]["type"], "client")
        self.assertEqual(compare_runs(sample("selective"), base)["status"], "clear")
        invalid["episodes"][0]["steps"][0]["calls"][0]["request"] = "forged"
        with self.assertRaisesRegex(ValueError, "observation"):
            as_run(invalid)

    def test_selection_identity_and_replay_are_required(self):
        base = sample("selective")
        reordered = sample("selective", cues=list(reversed(base["selection"]["cues"])))
        self.assertEqual(compare_runs(base, reordered)["status"], "clear")
        for options in (
            {"cues": ["signal"]},
            {"menu": "reverse"},
            {"rotations": [1]},
            {"panel": "calendar-slots"},
            {"histories": ["exception"]},
        ):
            with (
                self.subTest(options=options),
                self.assertRaisesRegex(ValueError, "panel"),
            ):
                compare_runs(base, sample("selective", **options))
        base["summary"] = {}
        with self.assertRaisesRegex(ValueError, "replay"):
            as_run(base)

    def test_cli_pairs_verified_files_and_refuses_a_partial_report(self):
        with (
            TemporaryDirectory() as folder,
            redirect_stdout(StringIO()) as stdout,
            redirect_stderr(StringIO()),
        ):
            a, b, out = (str(Path(folder) / (x + ".json")) for x in ("a", "b", "out"))
            Path(a).write_text(canonical(sample("selective")), encoding="utf8")
            Path(b).write_text(canonical(sample("prompted")), encoding="utf8")
            self.assertEqual(main([a, a]), 0)
            self.assertEqual(main([a, b, "--out", out]), 1)
            self.assertEqual(
                parse(Path(out).read_bytes())["summary"]["paths"]["lost"], 1
            )
            self.assertIn("ordinary  lost 1", stdout.getvalue())
            Path(b).write_text(canonical({"schema": autonomy.SCHEMA}), encoding="utf8")
            self.assertEqual(main([a, b]), 2)
