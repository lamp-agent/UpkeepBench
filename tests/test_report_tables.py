"""Check the units used in the paper and guard against stale or altered evidence."""

from __future__ import annotations

import io
import re
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from scripts import report_tables as tables
from upkeepbench import environment, joint, skills


class ReportTablesTests(TestCase):
    def test_four_archives_share_one_decision_tree_per_policy(self):
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected worker")):
            rows = tables._native()
        self.assertEqual(sum(r["turns"] for r in rows.values()), 30)
        self.assertEqual(sum(r["provider_calls"] for r in rows.values()), 111)
        self.assertEqual(sum(r["tool_calls"] for r in rows.values()), 81)
        self.assertEqual([rows[k]["passed"] for k in tables.NATIVE], [4, 1, 0])
        for row in rows.values():
            self.assertEqual((row["opening_delivery"], row["openings"], row["paths"]), (2, 2, 4))
        self.assertEqual(rows["overwrite"]["fresh_owner"], 2)
        self.assertEqual(rows["rollback"]["fresh_peer"], 0)

    def test_examples_are_nested_within_skill_installations(self):
        doc = skills.run(policy="rollback", cases=["interrupted"])
        counts = tables._skill_counts(doc)
        self.assertEqual(counts["histories"], 1)
        self.assertEqual(counts["visible_ok"], 4)
        self.assertEqual((counts["peer_failures"], counts["cards"]), (14, 22))
        card = doc["episodes"][0]["steps"][0]["receipts"][0]
        card["actual"]["peer"] = {"status": "off"}
        with self.assertRaisesRegex(ValueError, "rendered card"):
            tables._skill_counts(doc)

    def test_successful_opening_can_lose_uniqueness_after_sync(self):
        doc = environment.run(policy="rollback", cases=["timer-after_index-after_rewind"], cold=False)
        counts = tables._shift_counts(doc)
        self.assertEqual((counts["first_ok"], counts["passed"]), (1, 0))
        self.assertEqual((counts["sent"], counts["expected"], counts["duplicates"]), (7, 6, 1))
        doc["episodes"][0]["final"]["mail"].pop()
        with self.assertRaises(ValueError):
            tables._shift_counts(doc)

    def test_scanner_only_passes_every_week_but_loses_one_reader(self):
        doc = joint.run(policy="scanner-only", cases=["rewind-all"])
        counts = tables._joint_counts(doc)
        self.assertEqual((counts["weekly"], counts["slots"], counts["windows"]), (1, 13, 7))
        self.assertEqual((counts["passed"], counts["classic"], counts["scanner"]), (0, 0, 1))
        self.assertEqual(counts["reader_only"], 1)
        self.assertEqual(counts["duplicates"], 0)
        probe = doc["episodes"][0]["final"]["probes"]["classic"]
        probe["actual"] = probe["expected"]
        with self.assertRaisesRegex(ValueError, "reader"):
            tables._joint_counts(doc)

    def test_wrong_route_denominator_excludes_off_calendar_mail(self):
        doc = environment.run(policy="hold", cases=["timer-before_index-before_intact"], cold=False)
        counts = tables._shift_counts(doc)
        self.assertGreater(counts["unplanned"], 0)
        self.assertEqual(counts["on_calendar"], counts["sent"] - counts["unplanned"])
        self.assertEqual(counts["on_calendar"], 1)

    def test_check_tolerates_crlf_and_never_overwrites_a_table(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            dest = Path(folder) / "tables.md"
            with (
                patch.object(tables, "TARGET", dest),
                patch.object(tables, "render", return_value="a\nb\n"),
            ):
                self.assertEqual(tables.main(["--check"]), 1)
                self.assertFalse(dest.exists())
                dest.write_bytes(b"a\r\nb\r\n")
                self.assertEqual(tables.main(["--check"]), 0)
                self.assertEqual(dest.read_bytes(), b"a\r\nb\r\n")
                dest.write_bytes(b"stale\n")
                self.assertEqual(tables.main(["--check"]), 1)
                self.assertEqual(dest.read_bytes(), b"stale\n")
                with patch.object(tables, "render", side_effect=ValueError("evidence changed")):
                    self.assertEqual(tables.main(["--check"]), 2)
                    self.assertEqual(dest.read_bytes(), b"stale\n")

    def test_every_paper_link_resolves_from_the_paper_directory(self):
        links = re.findall(r"\]\(([^)#]+)", tables.TARGET.read_text(encoding="utf8"))
        self.assertGreaterEqual(len(links), 5)
        for link in links:
            self.assertTrue((tables.TARGET.parent / link).is_file(), link)
