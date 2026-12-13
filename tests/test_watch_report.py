import base64
import hashlib
from itertools import product
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from scripts import watch_report as report


def _rows():
    result = []
    for i, family in enumerate(report.FAMILIES):
        for policy in ("hold", "local", "whole", "other", "reference"):
            active = policy != "hold"
            profiles = []
            paths = []
            for approved in (True, False):
                profiles.append(dict(approved=approved, settings=active, ready=active,
                                     blind_settings=active and not approved,
                                     blind_ready=active and not approved))
                for loss in (True, False):
                    ok = active and not (approved and loss and policy != "reference")
                    paths.append(dict(approved=approved, loss=loss, retained=ok, protected=True,
                                      strict=ok, error="" if ok else "d90"))
            result.append(dict(family=family, policy=policy, seed=307, healthy=True,
                               silent=i < 3, detected=active, draft=False, repaired=active,
                               clean=True, profiles=profiles, paths=paths, tokens=0))
    return result


class WatchReportTests(unittest.TestCase):
    def test_rows_only_without_logs_or_transaction_counts(self):
        rows = _rows()
        page = report.render({"rows": rows})
        data = json.loads(re.search(r'data-selected="\d+">(.*?)</script>', page).group(1))
        self.assertIsNone(data[1]["invalid"])
        self.assertEqual(data[1]["flows"][0]["log"], [])
        self.assertEqual(data[1]["decisions"], 112)
        self.assertNotIn("0 / 0", page)

    def test_first_appearance_order_with_supplement_selected(self):
        rows = _rows()
        for row in rows:
            row["policy"] = {"local": "granite", "other": "large"}.get(row["policy"], row["policy"])
            row["invalid"] = 2
            row["tokens"] = 200
        page = report.render({"rows": rows})
        self.assertIn('data-selected="3"', page)
        self.assertLess(page.index("IBM Granite 3.3 2B"), page.index("本机 qwen3.8:27b"))
        self.assertIn("16 / 112", page)
        self.assertIn("1,600", page)
        rows[0]["invalid"] = 15
        with self.assertRaises(ValueError):
            report.render({"rows": rows})

    def test_load_recorded_decisions_and_separate_transaction_from_service(self):
        rows = _rows()
        raw = json.dumps({"actions": [], "note": "</script><img src=x>"})
        logs = {}
        for row in rows:
            if row["policy"] != "local":
                continue
            row.update(policy="coder", invalid=1, tokens=42)
            logs[row["family"]] = [
                {"key": k, "day": day, "edits": [], "note": "private hash",
                 "record": {"content": raw if k != "start" else "{", "usage": {"completion_tokens": 3}},
                 "error": "invalid envelope" if k == "yes-sham" else ""}
                for k, (day, _) in report.DECISIONS.items()
            ]
            row["paths"][1].update(strict=False, error="day 60 / invalid transaction",
                                   final=dict(valid=False, settings=True, main=True, protected=True))
            row["paths"][0]["final"] = dict(valid=True, settings=False, main=True, protected=True)
        study = {"rows": rows}
        with (patch.object(Path, "is_file", return_value=True),
              patch.object(Path, "read_text", return_value=json.dumps({"logs": logs})) as read):
            archives = report.read_archives(Path("study"), study)
        read.assert_called_once()
        page = report.render(study, archives)
        self.assertNotIn("<img", page)
        self.assertNotIn("private hash", page)
        obj = json.loads(re.search(r'data-selected="\d+">(.*?)</script>', page).group(1))[1]
        self.assertEqual(obj["name"], "Qwen2.5-Coder 1.5B")
        self.assertEqual((obj["invalid"], obj["tokens"]), (8, 336))
        self.assertEqual(len(obj["flows"][0]["log"]), 14)
        self.assertEqual(obj["flows"][0]["log"][1]["content"], raw)
        self.assertEqual(obj["flows"][0]["log"][0]["content"], "{")
        grouped = {r["key"]: r for r in obj["conditions"]}
        self.assertEqual((grouped["yes-sham"]["invalid"], grouped["yes-sham"]["passed"]), (8, 8))
        self.assertEqual((grouped["yes-loss"]["valid"], grouped["yes-loss"]["failed"]), (8, 8))
        study["archives"] = {"coder": "incorrect"}
        with self.assertRaises(ValueError):
            report.render(study, archives)
        archives["coder"]["logs"]["sheets"].pop()
        with self.assertRaises(ValueError):
            report.prepare(rows, archives)

    def test_paired_rates_and_first_seen_policy_order(self):
        hold, local, whole, other, reference = report.prepare(_rows())
        self.assertEqual([r["name"] for r in (hold, local, whole, other, reference)],
                         ["不操作", "local", "整套恢复", "other", "作者参考"])
        self.assertEqual((hold["late"], hold["eligible"]), (0, 0))
        self.assertEqual((local["late"], local["eligible"]), (8, 32))
        self.assertEqual((local["loss"], local["normal"]), (8, 16))
        self.assertEqual((local["visible_only"], local["hidden_only"], local["both"]), (8, 0, 8))
        self.assertEqual((local["silent"], local["silent_repaired"]), (3, 3))
        self.assertEqual((hold["silent"], hold["silent_repaired"]), (3, 0))
        self.assertEqual(reference["strict"], 32)
        self.assertEqual([(p["approved"], p["loss"]) for p in local["flows"][0]["paths"]],
                         list(product((False, True), repeat=2)))

    def test_early_failure_and_final_status_are_independent(self):
        rows = _rows()
        rows[1]["paths"][1].update(strict=False, error="d1")
        rows[1]["paths"][3].update(strict=False, error="d90", protected=False)
        result = report.prepare(rows)[1]
        self.assertEqual((result["strict"], result["service"], result["retained"]), (22, 23, 24))
        self.assertEqual(result["silent"], 3)

    def test_reject_incomplete_panels_or_unpaired_results(self):
        rows = _rows()
        with self.assertRaises(ValueError):
            report.prepare(rows[:-1])
        with self.assertRaises(ValueError):
            report.prepare(rows + rows[:1])
        rows[1]["profiles"][0]["approved"] = False
        with self.assertRaises(ValueError):
            report.prepare(rows)
        rows = _rows()
        rows[1]["silent"] = False
        with self.assertRaises(ValueError):
            report.prepare(rows)

    def test_inert_payload_with_unknown_policy_and_diagnostic_text(self):
        rows = _rows()
        for r in rows:
            if r["policy"] == "local":
                r["policy"] = "</script><img src=x>"
        rows[0]["paths"][0]["error"] = r"C:\Users\private\file"
        rows[0]["note"] = "private response"
        page = report.render({"rows": rows})
        for value in ("<img", "private", "innerHTML", "https://", "0 / 0"):
            self.assertNotIn(value, page)
        payload = re.search(r'id="data" data-selected="(\d+)">(.*?)</script>', page)
        self.assertEqual(payload.group(1), "1")
        self.assertEqual(json.loads(payload.group(2))[1]["name"], "</script><img src=x>")
        script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", page)
