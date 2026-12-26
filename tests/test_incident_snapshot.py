"""Portability counts every failed attempt, even after adapting the source paths."""

import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from upkeepbench.incidents import __main__ as cli
from upkeepbench.incidents import candidate, snapshot, sources, study


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items, cls.doc, _, _ = study.load()
        cls.plan, cls.ports, cls.record = snapshot.check(cls.items, cls.doc)

    def test_coverage_keeps_the_first_attempt(self):
        direct = self.record["summary"]["direct"]
        retry = self.record["summary"]["adapted"]
        self.assertEqual(len(direct["completed"]), 4)
        self.assertEqual(direct["unchanged"], ["memu-skills"])
        self.assertEqual(direct["counts"]["incomplete"], 31)
        self.assertEqual(direct["counts"]["historical"], 1)
        self.assertEqual(retry["counts"]["healthy"], 21)
        self.assertEqual(set(retry["completed"]), set(self.ports))
        self.assertEqual(
            set(self.items) - set(direct["completed"]) - set(self.ports), set(self.plan["unported"])
        )
        for name, port in self.ports.items():
            self.assertTrue(port.probe.endswith(self.items[name].probe))
            self.assertEqual(port.cases, self.items[name].cases)
            failed = self.record["direct"][name]["conditions"]
            self.assertTrue(all("observed" not in row for row in failed.values()))

    def test_tampering_cannot_convert_a_missing_path_into_a_healthy_result(self):
        evidence = deepcopy(self.record["direct"])
        evidence["nano-memory"]["conditions"] = self.record["adapted"]["nano-memory"]["conditions"]
        with self.assertRaisesRegex(ValueError, "missing input"):
            snapshot.inventory(
                self.items, self.doc, self.plan, self.ports, evidence, self.record["adapted"]
            )

    def test_immutable_dependency_and_reused_module(self):
        for name, path in (
            ("nano-trigger", "pydantic/alias_generators.py"),
            ("sdk-batch", "src/agents/memory/sqlite_session.py"),
        ):
            with self.subTest(name=name):
                adapted = deepcopy(self.record["adapted"])
                adapted[name]["files"][path]["sha256"] = "a" * 64
                with self.assertRaises(ValueError):
                    snapshot.inventory(
                        self.items, self.doc, self.plan, self.ports, self.record["direct"], adapted
                    )
        with patch.object(snapshot, "RECEIPT", "0" * 64), self.assertRaises(ValueError):
            snapshot.check(self.items, self.doc)

    def test_adapted_candidate_can_be_rescored_offline(self):
        name = "nano-trigger"
        target = self.plan["targets"][self.items[name].spec["repo"]]
        report = candidate.assess(
            {name: self.ports[name]}, self.doc, {name: self.record["adapted"][name]}, target
        )
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()) as printed:
            path = Path(tmp) / "run.json"
            study.save(path, report)
            self.assertEqual(cli.main(["inspect", str(path)]), 0)
            self.assertIn("healthy=2", printed.getvalue())
        with self.assertRaises(ValueError):
            candidate.validate({name: self.items[name]}, self.doc, report)

    def test_candidates_skip_missing_files_but_only_genuine_observations_can_match(self):
        name = "mem0-reset"
        target = self.plan["targets"][self.items[name].spec["repo"]]
        report = candidate.assess(
            {name: self.items[name]}, self.doc, {name: self.record["direct"][name]}, target
        )
        self.assertEqual(candidate.exit_code(report), 1)
        self.assertEqual(report["results"][name]["conditions"]["same-manager"]["status"], "historical")
        self.assertEqual(report["counts"]["healthy"], 2)
        observation = report["evidence"][name]["conditions"]["same-manager"]
        report = deepcopy(report)
        report["evidence"][name]["conditions"]["same-manager"] = {
            "observed": {**observation["observed"], "accepted": 0}
        }
        changed = candidate.assess({name: self.items[name]}, self.doc, report["evidence"], target)
        self.assertEqual(changed["counts"]["other_mismatch"], 1)
        self.assertEqual(changed["counts"]["historical"], 0)

    def test_demo_and_summary_need_no_services(self):
        with patch.object(sources, "_download") as fetch, patch.object(candidate.runtime, "run") as run:
            with redirect_stdout(StringIO()) as buf:
                self.assertEqual(cli.main(["demo"]), 0)
                self.assertEqual(cli.main(["snapshot"]), 0)
            self.assertIn("retained [5,6] -> [3,4,5,6]", buf.getvalue())
            self.assertIn("hermes-cron", buf.getvalue())
            run.assert_not_called()
            fetch.assert_not_called()
