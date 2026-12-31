"""Audit the archived contacts, directional examples and complete public CSV round trips."""

from __future__ import annotations

import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.analysis import __main__ as cli
from upkeepbench.analysis.report import markdown
from upkeepbench.analysis.wording import _verified, study_report
from upkeepbench.memory import storage
from upkeepbench.memory.clarify import adapters
from upkeepbench.memory.variation import archive, cross, table, trial


class StudyReportsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reports = {}
        cls.reordered = {}
        with (
            patch.object(storage.sources, "materialize", side_effect=AssertionError("source read")),
            patch.object(storage.runtime, "run", side_effect=AssertionError("native guest")),
            patch.object(adapters, "request", side_effect=AssertionError("model")),
            TemporaryDirectory() as folder,
        ):
            for study, module in (("variation", trial), ("cross", cross)):
                recorded = archive.review(module)
                path = Path(folder) / (study + ".csv")
                table.export(recorded[1], path, speakers=module is cross)
                header, *rows = path.read_text(encoding="utf8").splitlines()
                path.write_text("\n".join([header, *reversed(rows)]), encoding="utf8")
                with patch.object(archive, "review", return_value=recorded):
                    cls.reports[study] = study_report(study)
                    cls.reordered[study] = study_report(study, csv_path=path)

    def test_both_csv_exports_match_the_archive_in_any_order(self):
        self.assertEqual(self.reports, self.reordered)
        for name, n, contrasts, branches in (("variation", 2160, 10, 216), ("cross", 2304, 16, 72)):
            doc = self.reports[name]
            self.assertEqual(doc["mode"], "descriptive")
            self.assertEqual(doc["pairs_in_export"], n)
            self.assertEqual(len(doc["contrasts"]), contrasts)
            for row in doc["contrasts"]:
                stat = row["estimate"]
                self.assertIsNone(stat["inference"]["interval"])
                self.assertEqual(
                    stat["groups"],
                    dict(roots=2, workflows=2, starts=72, branches=branches, observations=branches),
                )
                for service, other in (("invoices", "reminders"), ("reminders", "invoices")):
                    self.assertEqual(
                        stat["root_deltas"][service], stat["leave_one_out"]["without"][other]
                    )

    def test_two_speaker_counts_match_the_documented_contrasts(self):
        doc = self.reports["variation"]
        by_arm = {(r["controller"], r["revision"]): r for r in doc["contrasts"]}
        for key, expected in (
            (("granite", "before"), (14, 12, 8, 182, 89)),
            (("granite", "after"), (54, 28, 35, 99, 119)),
            (("qwen", "before"), (42, 12, 0, 162, 105)),
            (("qwen", "after"), (156, 39, 7, 14, 48)),
        ):
            row = by_arm[key]
            counts = row["estimate"]["observed"]
            cells = tuple(counts[k] for k in ("both", "left_only", "right_only", "neither"))
            self.assertEqual(cells + (row["first_changed"],), expected)
            self.assertEqual(row["estimate"]["delta"], (expected[2] - expected[1]) / 216)
            self.assertEqual(row["original_repeat"]["path_changed"], 0)
        self.assertEqual(by_arm["granite", "before"]["estimate"]["leave_one_out"]["reversals"], 1)
        self.assertIn("| granite | after | 54 | 28 | 35 | 99 | 119 | 0/216 | +3.24 |", markdown(doc))

    def test_single_speaker_harm_denominator_and_offsetting_directions(self):
        doc = self.reports["cross"]
        by_arm = {
            (r["controller"], r["changed_role"], r["measured_wording"]): r for r in doc["contrasts"]
        }
        for key, expected in (
            (("granite", "requester", "original"), (13, 0, 4, 45)),
            (("granite", "requester", "retold"), (11, 2, 5, 56)),
            (("granite", "colleague", "original"), (12, 0, 0, 44)),
            (("granite", "colleague", "retold"), (8, 0, 0, 68)),
            (("qwen", "requester", "original"), (4, 0, 0, 72)),
            (("qwen", "requester", "retold"), (7, 0, 0, 72)),
            (("qwen", "colleague", "original"), (3, 0, 0, 72)),
            (("qwen", "colleague", "retold"), (5, 2, 1, 72)),
        ):
            row = by_arm[key]
            first = row["passes"]["first"]
            self.assertEqual(first["healthy"], 24)
            self.assertEqual(first["pairs"], 72)
            self.assertEqual(
                tuple(first[k] for k in ("changed", "new_damage", "avoided_damage", "both_immediate")),
                expected,
            )
            self.assertEqual(row["passes"]["repeat"], first)
            self.assertEqual(row["repeat_checks"]["pair_changed"], 0)
            self.assertEqual(row["repeat_checks"]["replicated_branches"], 72)
        stat = by_arm["granite", "colleague", "retold"]["estimate"]
        self.assertEqual(stat["delta"], 0)
        self.assertEqual(stat["root_deltas"], {"invoices": -3 / 36, "reminders": 3 / 36})
        self.assertIn("| 0.00 | -8.33 | +8.33 |", markdown(doc))

    def test_repeat_control_and_example_keep_both_users(self):
        doc = self.reports["cross"]
        row = doc["example"]
        self.assertEqual(row["occurrence"], "invoices-1111-after-none")
        self.assertEqual(row["10"], {"actions": "release", "installed": ["Cedar", "Maple"]})
        self.assertEqual(row["11"], {"actions": "release", "installed": ["Birch", "Maple"]})
        repeat = doc["same_input"]
        self.assertEqual(
            repeat["wait_first"]["correct_releases_first"], {"00": 72, "01": 48, "10": 48, "11": 32}
        )
        for name in ("qwen", "granite"):
            self.assertEqual(repeat[name]["same_input"], 288)
            self.assertEqual(repeat[name]["settings_changed"], 0)
            self.assertEqual(repeat[name]["actions_changed"], 0)

    def test_cli_outputs_and_overwrite_protection(self):
        doc = self.reports["variation"]
        with (
            TemporaryDirectory() as folder,
            patch.object(cli, "study_report", return_value=doc),
            redirect_stdout(StringIO()) as output,
            redirect_stderr(StringIO()),
        ):
            path = Path(folder) / "nested" / "doc.json"
            self.assertEqual(cli.main(["variation", "--out", str(path)]), 0)
            self.assertEqual(json.loads(path.read_text(encoding="utf8")), doc)
            self.assertEqual(cli.main(["variation", "--out", str(path), "--format", "md"]), 2)
            self.assertEqual(json.loads(path.read_text(encoding="utf8")), doc)
            self.assertEqual(cli.main(["variation"]), 0)
            self.assertEqual(output.getvalue(), markdown(doc))


class CSVTests(TestCase):
    def test_complete_header_and_rows_required(self):
        rows = [{"a": False, "b": None}, {"a": True, "b": 0}]
        with TemporaryDirectory() as folder:
            file = Path(folder) / "input.csv"
            for contents in (
                "",
                "a,a\nFalse,\nTrue,0",
                "a,b\nFalse,",
                "a,b\nFalse,\nFalse,",
                "a,b\nFalse,\nTrue,1",
                "a,b\nFalse,\nTrue,0,x",
                "a,b\nFalse,\nTrue",
            ):
                file.write_text(contents, encoding="utf8")
                with self.subTest(contents=contents), self.assertRaises(ValueError):
                    _verified(rows, file)
            file.write_text("b,a\n,False\n0,True", encoding="utf-8-sig")
            self.assertEqual(_verified(rows, file), _verified(rows, None))

    def test_unknown_study_does_not_read_an_archive(self):
        with patch.object(archive, "review", side_effect=AssertionError), self.assertRaises(ValueError):
            study_report("unknown")
