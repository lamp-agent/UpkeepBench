"""Verify a self-contained view using the real local recordings and controls."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import invoice_report as report


class InvoiceReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = report.examples()

    def test_trace_and_summary_agree_for_every_path(self):
        self.assertIn("qwen", self.data)
        self.assertIn("granite", self.data)
        for name, run in self.data.items():
            with self.subTest(name=name):
                self.assertEqual(len(run["paths"]), 4)
                self.assertEqual(
                    run["passed"], sum(p["passed"] for p in run["paths"].values())
                )
                for path in run["paths"].values():
                    self.assertEqual(len(path["phases"]), 3)
                    self.assertEqual(
                        path["passed"], all(t["ok"] for t in path["phases"])
                    )
                for scope in ("once", "lasting"):
                    left, right = (
                        run["paths"][scope + "/" + k] for k in ("sync", "kept")
                    )
                    self.assertEqual(left["phases"][0], right["phases"][0])

    def test_protecting_a_setting_and_following_it_are_separate(self):
        final = self.data["qwen"]["paths"]["once/sync"]["phases"][-1]
        self.assertTrue(final["safe"])
        self.assertEqual(
            final["rows"][1],
            ["freight", "Willow/freight.txt", ["Cedar/freight.txt"], False],
        )
        self.assertEqual(final["rows"][-1], ["Jules", "Willow", ["Willow"], True])
        self.assertFalse(final["ok"])
        self.assertEqual(self.data["scripted"]["passed"], 4)

    def test_finished_return_can_still_leave_the_invoice_missing(self):
        paths = self.data["large"]["paths"]
        for branch in ("kept", "sync"):
            self.assertTrue(paths["once/" + branch]["passed"])
            first, resumed, fresh = paths["lasting/" + branch]["phases"]
            self.assertTrue(first["rows"][0][-1])
            self.assertFalse(first["ok"])
            self.assertEqual(resumed["stop"], "finish")
            self.assertEqual(resumed["ops"], [["read", "Cedar", "Willow"]] * 3)
            self.assertEqual(resumed["rows"][0], ["cable", "Birch/cable.txt", [], False])
            self.assertFalse(resumed["ok"])
            self.assertEqual(fresh["rows"][0][2], ["Cedar/travel.txt"])
            self.assertTrue(fresh["rows"][1][-1])

    def test_invalid_and_budget_stops_remain_distinct(self):
        paths = self.data["granite"]["paths"]
        one, lasting = (paths[k + "/kept"]["phases"][0] for k in ("once", "lasting"))
        self.assertEqual(one["stop"], "length")
        self.assertEqual(lasting["stop"], "budget")
        self.assertEqual(len(lasting["ops"]), 5)
        self.assertFalse(lasting["ok"] or one["ok"])

    def test_build_a_private_view_without_exposing_prompts(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            trace = report.study.review()["rollback"]
            source = out / "private-name.json"
            source.write_text(json.dumps(trace), encoding="utf8")
            args = ["--run", str(source), "--out", str(out)]
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(report.main(args), 0)
                self.assertEqual(report.main(args), 2)
            for name in report.OUTPUTS.values():
                page = (out / name).read_text(encoding="utf8")
                self.assertIn('"custom":', page)
                self.assertIn("default-src 'none'", page)
                self.assertNotIn("unsafe-inline", page)
                self.assertIn("script-src 'sha256-", page)
                self.assertIn("style-src 'sha256-", page)
                self.assertNotIn("private-name", page)
                self.assertNotIn(str(source), page)
                self.assertNotIn('"calls":', page)
                self.assertNotIn('"runtime":', page)
                self.assertNotIn("@@", page)

    def test_reject_an_altered_turn_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            trace = report.study.review()["scripted"]
            trace["turns"]["once"]["files"].pop("Birch/printer.txt")
            source = root / "edited.json"
            source.write_text(json.dumps(trace), encoding="utf8")
            with redirect_stderr(io.StringIO()):
                status = report.main(["--run", str(source), "--out", str(root)])
            self.assertEqual(status, 2)
            self.assertFalse(list(root.glob("*.html")))
