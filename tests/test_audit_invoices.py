"""Verify reconstructed invoice evidence against the four archived execution formats."""

from __future__ import annotations

import contextlib
import io
import unittest
from pathlib import Path

from scripts import audit_invoices as audit
from upkeepbench.lab.guest import parse

ROOT = Path(__file__).resolve().parents[1] / "studies/native-v0.15"


def records(model):
    return {
        k: parse((ROOT / model / f"{k}.json").read_bytes())
        for k in audit.transfer.RUNNERS
    }


class InvoiceAuditTests(unittest.TestCase):
    def test_shared_openings_count_once_per_policy(self):
        rows = audit.controls()
        self.assertEqual(
            {k: v["passed"] for k, v in rows.items()},
            {"scripted": 4, "overwrite": 1, "rollback": 0},
        )
        self.assertEqual(sum(r["provider_calls"] for r in rows.values()), 111)
        self.assertEqual(sum(r["tool_calls"] for r in rows.values()), 81)
        self.assertEqual(sum(r["requested_invoices"] for r in rows.values()), 42)
        self.assertEqual(sum(r["correct_final_locations"] for r in rows.values()), 34)
        self.assertTrue(all(not v["repeated_path_write_counts"] for v in rows.values()))

    def test_two_duplicate_writes_are_not_two_more_correct_files(self):
        matched, report = audit.read(ROOT / "qwen")
        self.assertEqual(report["provider_calls"], matched["counts"]["provider_calls"])
        self.assertEqual(report["provider_calls"], 26)
        self.assertEqual(report["invoice_writes"], 16)
        self.assertEqual(report["correct_final_locations"], 6)
        self.assertEqual(report["correct_with_one_write"], 4)
        self.assertEqual(
            report["repeated_path_write_counts"],
            {
                f"lasting/{branch}/resume": {"Birch/cable.txt": 2}
                for branch in ("kept", "sync")
            },
        )

    def test_reused_reads_are_distinct_tool_calls(self):
        docs = records("granite")
        report = audit.crosscheck(docs)
        self.assertEqual(report["hermes_reused_reads"], 12)
        self.assertEqual(report["tool_calls"], 15)
        self.assertEqual(report["invoice_writes"], 0)
        obs = docs["hermes"]["observations"]["lasting"]
        obs["receipts"][1]["dedup"] = False
        with self.assertRaisesRegex(ValueError, "read reference"):
            audit.crosscheck(docs)

    def test_agreement_between_runners_cannot_override_raw_decisions(self):
        docs = records("qwen")
        for doc in docs.values():
            doc["paths"]["once/sync"]["passed"] = True
            doc["counts"]["passed"] = 1
        with self.assertRaisesRegex(ValueError, "paths"):
            audit.crosscheck(docs)

    def test_omitted_writes_even_if_final_files_are_intact(self):
        for name in ("hermes", "agents_sdk", "openclaw"):
            with self.subTest(name=name):
                docs = records("qwen")
                obs = docs[name]["observations"]["lasting/sync/resume"]
                if name == "hermes":
                    obs["operations"].remove(["write", "Birch/cable.txt"])
                elif name == "agents_sdk":
                    del obs["new_items"][1:3]
                else:
                    obs["tools_digest"] = "0" * 64
                with self.assertRaisesRegex(ValueError, "lasting/sync/resume"):
                    audit.crosscheck(docs)

    def test_missing_runners_stop_cli(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(audit.main(["--pilot", str(ROOT / "absent")]), 2)
        self.assertIn("invoice audit", err.getvalue())


if __name__ == "__main__":
    unittest.main()
