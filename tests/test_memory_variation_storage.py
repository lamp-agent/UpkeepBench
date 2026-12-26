"""Make reused transactions and additional native evidence independently auditable."""

from __future__ import annotations

import csv
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.memory import reference, storage
from upkeepbench.memory.clarify import adapters, engine, protocol
from upkeepbench.memory.design import PILOTS
from upkeepbench.memory.variation import __main__ as cli
from upkeepbench.memory.variation import archive, cross, ledger, table, trial


class LedgerTests(TestCase):
    def setUp(self):
        self.store = reference.Simulator()
        cases = protocol.cases()
        engine._seed(cases[0], self.store)
        self.parent = storage.pack(self.store.views)
        engine._seed(cases[1], self.store)
        self.doc = ledger.pack(self.store.views, self.parent)

    def test_reused_and_new_records_form_an_exact_union(self):
        self.assertEqual(self.doc["reused"], sorted(self.parent["transitions"]))
        self.assertFalse(set(self.doc["new"]["transitions"]) & set(self.doc["reused"]))
        self.assertEqual(ledger.restore(self.doc, self.parent), storage.pack(self.store.views))

    def test_changed_reused_view_or_parent_is_rejected(self):
        key = self.doc["reused"][0]
        changed = deepcopy(self.store.views)
        changed[key]["user"] = "other"
        with self.assertRaisesRegex(ValueError, "earlier request"):
            ledger.pack(changed, self.parent)
        for change in (
            {"parent": "f" * 64},
            {"reused": ["other"]},
            {"reused": [key, key]},
            {"reused": [key, 1]},
            {"new": self.parent},
            {"x": True},
        ):
            with self.assertRaises(ValueError):
                ledger.restore({**self.doc, **change}, self.parent)

    def test_speaker_and_full_wording_protocols_are_separate(self):
        self.assertNotEqual(cross.checked(), trial.checked())
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(folder) / "local.json"
            self.assertEqual(
                cli.main(["run", "--speakers", "--policy", "wait_first", "--out", str(path)]), 0
            )
            self.assertEqual(cli.main(["inspect", str(path)]), 2)
            self.assertEqual(cli.main(["inspect", str(path), "--speakers"]), 0)
            with patch.object(storage.Store, "rerun", side_effect=ValueError("different files")):
                out = Path(folder) / "results.csv"
                self.assertEqual(
                    cli.main(["inspect", str(path), "--speakers", "--fresh", "--csv", str(out)]), 2
                )
                self.assertFalse(out.exists())


class PublishedSpeakersTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with (
            patch.object(storage.sources, "materialize", side_effect=AssertionError("source read")),
            patch.object(storage.runtime, "run", side_effect=AssertionError("native guest")),
            patch.object(adapters, "request", side_effect=AssertionError("model")),
        ):
            cls.reports, cls.traces, cls.store = archive.review(cross)

    def test_calls_denominators_and_paired_outcomes(self):
        self.assertEqual(set(self.reports), set(PILOTS) | set(cross.CONTROLS))
        for label, report in self.reports.items():
            self.assertEqual(len(self.traces[label]), 576)
            self.assertEqual(len(report["strata"]), 8)
            self.assertEqual(report["repeat"]["same_input"], 288)
            self.assertGreaterEqual(report["cost"]["calls"], 576)
            self.assertLessEqual(report["cost"]["calls"], 1152)
            for key, row in report["strata"].items():
                self.assertEqual(row["pairs"], 72)
                self.assertEqual(row["healthy"], 24)
                self.assertEqual(
                    sum(row[k] for k in ("new_damage", "avoided_damage", "damage_both", "healthy_both")),
                    24,
                )
                self.assertLessEqual(row["changed_both_immediate"], row["changed"])
                self.assertLessEqual(row["both_immediate"], row["both_released"])
                self.assertLessEqual(row["correct_to_wrong"] + row["wrong_to_correct"], row["changed"])
                if label in cross.CONTROLS:
                    self.assertEqual(row["changed"], 0)

    def test_public_example_holds_user_wording_fixed_and_changes_only_one_value(self):
        tag = "invoices-1111-after-none"
        for attempt in cross.REPEATS:
            a, b = [self.traces["qwen"][cross.episode(attempt, cell, tag)] for cell in ("10", "11")]
            self.assertEqual((a["targets"], a["initial"]), (["Cedar", "Maple"], ["Cedar", "Aspen"]))
            self.assertEqual(a["installed"], a["targets"])
            self.assertEqual(b["installed"], ["Birch", "Maple"])
            self.assertEqual((a["actions"], b["actions"]), (["release"], ["release"]))
            self.assertEqual(b["regressions"], 1)

    def test_csv_rows_count_the_contrast_and_not_the_episode_as_the_unit(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "speakers.csv"
            n = table.export(self.traces, path, speakers=True)
            with path.open(encoding="utf8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), n)
            self.assertEqual(n, 4 * 2 * 2 * 2 * 72)
            for name, report in self.reports.items():
                for group, values in report["strata"].items():
                    selected = [
                        r
                        for r in rows
                        if r["controller"] == name
                        and "/".join(r[k] for k in ("repeat", "changed_role", "measured_wording"))
                        == group
                    ]
                    self.assertEqual(len({r["occurrence"] for r in selected}), 72)
                    for key in ("healthy", "new_damage", "changed", "avoided_damage"):
                        self.assertEqual(sum(r[key] == "True" for r in selected), values[key])
