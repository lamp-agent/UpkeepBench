"""Exercise the paper's table checks with one shared, in-process eight-arm run."""

from __future__ import annotations

from unittest import TestCase
from unittest.mock import patch

from scripts import check_paper as paper


class PaperTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (paper.PAPER / "README.md").read_text(encoding="utf8")
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected worker")):
            cls.expected = paper.evidence()

    def test_published_tables_match_their_evidence(self):
        self.assertEqual({k: len(v) for k, v in self.expected.items()}, {3: 6, 4: 6, 5: 8, 6: 4})
        paper.check(self.text.replace("\n", "\r\n"), self.expected)

    def test_changed_count_denominator_slot_or_verdict_is_detected(self):
        edits = [
            (3, "28 | 1,344 | 192", "28 | 1,345 | 192"),
            (4, "49/86 right once", "49/92 right once"),
            (5, "Skill | - | Fail | Fail | 2", "Skill | Fail | - | Fail | 2"),
            (6, "Owner's visit rows | 12 | 3 | 0", "Owner's visit rows | 12 | 0 | 3"),
        ]
        for section, original, revised in edits:
            with self.subTest(section=section):
                self.assertIn(original, self.text)
                with self.assertRaisesRegex(ValueError, f"section {section}"):
                    paper.check(self.text.replace(original, revised), self.expected)

    def test_duplicate_or_missing_rows_cannot_cancel(self):
        row = next(line for line in self.text.splitlines() if line.startswith("| Qwen, leave as saved"))
        for replacement in ("", row + "\n" + row):
            with self.assertRaisesRegex(ValueError, "section 3"):
                paper.check(self.text.replace(row, replacement), self.expected)

    def test_reference_table_uses_the_named_business_columns(self):
        source = (paper.PAPER / "tables.md").read_text(encoding="utf8")
        wrong = source.replace("86/86", "85/86")
        self.assertNotEqual(paper._lifecycle(wrong), self.expected[4])

    def test_unmatched_sync_is_rejected(self):
        with patch.object(paper.joint, "run", return_value={"sync": {"matched": False}}) as run:
            with self.assertRaisesRegex(ValueError, "matched"):
                paper._sync()
            self.assertEqual(run.call_args.kwargs["policy"], "delay")
            self.assertEqual(len(run.call_args.kwargs["cases"]), 8)
            self.assertFalse(run.call_args.kwargs["cold"])
