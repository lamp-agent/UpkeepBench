"""Cross-runner checks must bind the same decisions, not just the same four scores."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path

from upkeepbench.incidents.study import save
from upkeepbench.lab.guest import parse
from upkeepbench.native import transfer
from upkeepbench.native.__main__ import main


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = {
            name: module.review() for name, module in transfer.RUNNERS.items()
        }
        cls.filing = {name: data["scripted"] for name, data in cls.bundle.items()}

    def test_matched_counts_decisions_are_not_multiplied(self):
        all_runs = transfer.controls()
        rows = [
            all_runs[key]["counts"] for key in ("scripted", "overwrite", "rollback")
        ]
        self.assertEqual([r["passed"] for r in rows], [4, 1, 0])
        self.assertEqual([r["opening_delivery"] for r in rows], [2, 2, 2])
        self.assertEqual(sum(r["provider_calls"] for r in rows), 111)
        self.assertEqual(sum(r["tool_calls"] for r in rows), 81)
        for row in all_runs.values():
            self.assertEqual(len(row["runner_evidence"]), 4)
            self.assertEqual(len(row["paths"]), 4)
            self.assertEqual(sum(row["stops"].values()), 10)
            self.assertEqual(sum(row["usage_once"].values()), 0)

    def test_valid_but_different_reports_rejected(self):
        for runner in transfer.RUNNERS:
            with self.subTest(runner=runner):
                mixed = {**self.filing, runner: self.bundle[runner]["overwrite"]}
                with self.assertRaises(ValueError):
                    transfer.inspect(mixed)
                missing = dict(self.filing)
                del missing[runner]
                with self.assertRaises(ValueError):
                    transfer.inspect(missing)

    def test_direct_observation_checks(self):
        for name, field, value in (
            ("agents_sdk", "files", {}),
            ("openclaw", "files_digest", "0" * 64),
            ("openclaw", "requests", []),
            ("openclaw", "tools_digest", "e" * 64),
            ("hermes", "files_sha256", "b" * 64),
        ):
            with self.subTest(name=name, field=field):
                data = deepcopy(self.filing)
                data[name]["observations"]["lasting"][field] = value
                with self.assertRaisesRegex(ValueError, "lasting"):
                    transfer._align(data)
                with self.assertRaises(ValueError):
                    transfer.inspect(data)

    def test_disk_reader_and_expected_summary(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            folder = Path(temp)
            summary = folder / "summary.json"
            for k, v in self.filing.items():
                save(folder / f"{k}.json", v)
            args = ["inspect", str(folder)]
            self.assertEqual(main([*args, "--out", str(summary)]), 0)
            self.assertEqual(
                parse(summary.read_bytes())["scripted"], transfer.inspect(self.filing)
            )
            self.assertEqual(main([*args, "--expect", str(summary)]), 0)
            self.assertEqual(main([*args, "--out", str(summary)]), 2)
            summary.write_text("{}")
            self.assertEqual(main([*args, "--expect", str(summary)]), 2)
