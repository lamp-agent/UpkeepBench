"""Validate fresh local trials and recompute the official matched comparisons."""

from __future__ import annotations

import csv
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.memory import reference, storage
from upkeepbench.memory.clarify import adapters
from upkeepbench.memory.design import PILOTS
from upkeepbench.memory.variation import __main__ as cli
from upkeepbench.memory.variation import archive, pairs, table, trial


class LocalTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = archive.run(policy="offset")

    def test_guessed_answers_and_interruption_counts_survive_export(self):
        results, traces, store = archive.inspect(self.doc)
        self.assertEqual(reference.verify(store), self.doc["transitions"])
        self.assertNotIn("repeat", results["offset"])
        with TemporaryDirectory() as folder:
            output = Path(folder) / "paired.csv"
            self.assertEqual(table.export(traces, output), 432)
            with output.open(encoding="utf8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len({r["occurrence"] for r in rows}), 432)
            self.assertEqual(Counter(r["outcome"] for r in rows), {"both": 87, "original_only": 345})
            for arm in trial.ARMS:
                self.assertEqual(len({r[arm + "_first_input"] for r in rows}), 312)
                for side in ("before", "after"):
                    values = results["offset"]["scores"][arm][side]
                    for key in ("waits", "asks", "regressions"):
                        self.assertEqual(
                            sum(int(r[arm + "_" + key]) for r in rows if r["revision"] == side),
                            values[key],
                        )
            with self.assertRaises(FileExistsError):
                table.export(traces, output)

    def test_rejects_changed_inputs_or_results(self):
        for key in self.doc:
            damaged = {**self.doc, key: None}
            with self.subTest(key=key), self.assertRaises(ValueError):
                archive.inspect(damaged)
        changed = deepcopy(self.doc)
        changed["results"]["wording"]["before"]["both"] += 1
        with self.assertRaises(ValueError):
            archive.inspect(changed)

    def test_adapter_does_not_get_labels_and_local_replay_calls_nobody(self):
        class Trusted:
            def __init__(self):
                self.actor = pairs.actor("annotated")

            def identity(self):
                return {"type": "client", "python_sha256": "e" * 64}

            def __call__(self, tag, turn, body):
                if any(k in body for k in ("arm", "tag", "targets", "group", "revision")):
                    raise AssertionError("internal labels reached the adapter")
                return self.actor(tag, turn, body)

        doc = archive.run(actor=Trusted())
        with patch.object(Trusted, "__call__", side_effect=AssertionError("live call")):
            results, _, _ = archive.inspect(doc)
        self.assertEqual(results["client"]["wording"]["before"]["both"], 216)
        doc["records"]["original"] = doc["records"]["retold"]
        with self.assertRaises(ValueError):
            archive.inspect(doc)

    def test_cli_rejects_mixed_collection_modes_and_existing_files(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(folder) / "run.json"
            for extra in (["--work", folder], ["--port", "8181"]):
                self.assertEqual(cli.main(["run", "--policy", "offset", "--out", str(path), *extra]), 2)
                self.assertFalse(path.exists())
            path.write_text("keep", encoding="utf8")
            self.assertEqual(cli.main(["run", "--policy", "offset", "--out", str(path)]), 2)
            self.assertEqual(path.read_text(encoding="utf8"), "keep")

    def test_publication_requires_an_actual_store(self):
        with self.assertRaisesRegex(ValueError, "native"):
            archive.publish(reference.Simulator(), {})


class PublishedTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with (
            patch.object(storage.runtime, "run", side_effect=AssertionError("live worker")),
            patch.object(adapters, "request", side_effect=AssertionError("live model")),
            patch.object(storage.sources, "materialize", side_effect=AssertionError("source access")),
        ):
            cls.reports, cls.traces, cls.store = archive.review()

    def test_full_coverage_on_each_wording(self):
        self.assertEqual(set(self.reports), set(PILOTS) | set(pairs.POLICIES))
        self.assertEqual(len(list(table.rows(self.traces))), 2160)
        for name, report in self.reports.items():
            for arm, version in report["scores"].items():
                self.assertEqual(len(self.traces[name][arm]), 432)
                self.assertGreaterEqual(version["cost"]["calls"], 432)
                self.assertLessEqual(version["cost"]["calls"], 1008)
                for side, solvable in (("before", 198), ("after", 216)):
                    self.assertEqual(version[side]["guaranteed_possible"], solvable)
                    self.assertEqual(version[side]["healthy_fields"], 144)
                    self.assertEqual(version[side]["jobs"], 216)
            self.assertEqual("repeat" in report, name in PILOTS)
            if name in PILOTS:
                self.assertEqual(report["identity"]["weights_sha256"], PILOTS[name]["weights_sha256"])

    def test_pairs_are_counted_in_both_directions(self):
        for name, report in self.reports.items():
            for side, r in report["wording"].items():
                counts = report["scores"]
                self.assertEqual(r["batches"], 216)
                self.assertEqual(sum(r[k] for k in ("both", "left_only", "right_only", "neither")), 216)
                self.assertEqual(counts["original"][side]["efficient"], r["both"] + r["left_only"])
                self.assertEqual(counts["retold"][side]["efficient"], r["both"] + r["right_only"])
                self.assertLessEqual(r["first_changed"], r["path_changed"])
                if name == "annotated":
                    self.assertEqual(r["both"], 216)
                if name in PILOTS:
                    self.assertEqual(report["repeat"][side]["batches"], 216)

    def test_scheduled_copies_are_the_correct_messages(self):
        store = reference.Simulator()
        panels = pairs.prepare(store)
        for arm in trial.ARMS:
            for start in panels[arm][0]:
                for runs in self.traces.values():
                    trace = runs[arm][start.tag]
                    self.assertEqual(trace["targets"], list(start.targets))
                    if "wait" in trace["actions"]:
                        self.assertIsNotNone(start.replay)
                    self.assertLessEqual(trace["asks"], 1)
                    self.assertLessEqual(trace["waits"], 1)
