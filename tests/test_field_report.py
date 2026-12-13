from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import field_report as report


def _conflicts():
    rows = []
    for i, (family, approved, accepted) in enumerate(product(report.FAMILIES, (False, True), (False, True))):
        rows.append({"family": family, "approved": approved, "accepted": accepted,
                     "primary": True, "peer": not accepted, "passed": not accepted, "checks": 8,
                     "error": "", "failed": ["second reader"] if accepted else [],
                     "key": str(i), "before": str(i // 2), "note": "not public"})
    return {"rows": rows[::-1], "manifest": {}, "parent_sha256": "pilot",
            "summary": {"trials": 16, "pairs": 8, "both": 0, "passed": 8, "primary_pass": 16,
                        "peer_pass": 8, "accepted_pass": 0, "declined_pass": 8}}


class FieldReportTests(unittest.TestCase):
    def test_match_pairs_and_recompute_counts(self):
        pilot = {"manifest": {}, "action_sha256": "pilot"}
        result = report._merge(_conflicts(), pilot, {})
        self.assertEqual(result["counts"]["both"], 0)
        self.assertEqual(result["cases"][0]["family"], "bikes")
        self.assertFalse(result["cases"][0]["accepted"])
        self.assertNotIn("note", result["cases"][0])
        broken = _conflicts()
        broken["rows"][0]["before"] = "different"
        with self.assertRaises(ValueError):
            report._merge(broken, pilot, {})
        broken = _conflicts()
        broken["summary"]["both"] = 8
        with self.assertRaises(ValueError):
            report._merge(broken, pilot, {})

    def test_evidence_includes_null_but_omits_debug_data(self):
        pre = {"pass": False, "observed": {"error": "exception", "detail": "private"}, "expected": None}
        post = {"pass": True, "observed": {"value": None}, "expected": None}
        proof = report._check(r"C:\Users\example\file", pre, post)
        self.assertEqual(proof["values"], ["执行失败", "null", "null"])
        self.assertNotIn("Users", str(proof))
        self.assertNotIn("private", str(proof))
        with self.assertRaises(ValueError):
            report._check("incorrect pass", pre, {**post, "observed": {"value": False}})

    def test_only_named_inputs_and_fresh_output(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "dev"
            out = Path(folder) / "report.html"
            with (patch.object(Path, "read_bytes", autospec=True, return_value=b"{}") as read,
                  patch.object(report, "render", return_value="<p>报告</p>")):
                report.generate(source, out)
                self.assertEqual([call.args[0] for call in read.call_args_list], [
                    source / (name + ".json") for name in (
                        "eval-pilot", "eval-hold", "eval-first", "eval-latest",
                        "merge-pilot", "merge-latest", "merge-reference")])
                with self.assertRaises(FileExistsError):
                    report.generate(source, out)
            self.assertEqual(out.read_text(encoding="utf-8"), "<p>报告</p>")
