"""Check that report controls describe actual paired deliveries and never embed controller replies."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import followup_report as report
from upkeepbench.followup import study


def unpack(html):
    return json.loads(html.split('id="data">', 1)[1].split("</script>", 1)[0])


def small(policy="once", **cohort):
    return study.run(policy=policy, cohort={"case": report.EXAMPLE, **cohort}, cold=False)


class FollowupReportTest(unittest.TestCase):
    def test_default_case_and_verified_day_outcomes(self):
        data = unpack(report.render(small()))
        self.assertEqual(data["defaultCase"], "first-11-invoices-1111-after-none/Quinn")
        case = data["pairs"][report.EXAMPLE]
        self.assertEqual(case["kind"], "damage")
        self.assertEqual(case["flags"], ["lost", "recurrence"])
        self.assertEqual(data["receiptDay"], 7)
        self.assertEqual(data["days"], [1, 7, 14, 30])
        applied = [data["steps"][i] for i in case["applied"]]
        withheld = [data["steps"][i] for i in case["withheld"]]
        self.assertEqual([s["correct"] for s in applied], [False, True, False, False])
        self.assertTrue(all(s["correct"] for s in withheld))
        self.assertEqual(applied[2]["deliveries"][0], ["Quinn", "supplies-14-Quinn.pdf", "Birch"])
        self.assertEqual(withheld[2]["deliveries"][0], ["Quinn", "supplies-14-Quinn.pdf", "Cedar"])
        self.assertEqual(applied[1]["authorized"]["Jules"], "Willow")
        self.assertTrue(applied[1]["supported"] and applied[2]["reverted"])

    def test_filters_count_pairs_separately_from_jobs(self):
        doc = study.run(policy="once", cohort={"service": "reminders", "cell": "10"}, cold=False)
        data = unpack(report.render(doc, "en"))
        self.assertEqual(len(data["pairs"]), 72)
        self.assertEqual(data["bases"], 36)
        self.assertEqual(data["counts"]["all"], len(doc["pairs"]))
        self.assertEqual(data["summary"]["jobs_per_arm"], 4 * len(doc["pairs"]))
        self.assertEqual(data["defaultCase"], doc["pairs"][0]["start"]["key"])
        for name in report.FILTERS[1:]:
            keys = {s["start"]["key"] for s in doc["pairs"] if s["outcome"][name]}
            self.assertEqual(keys, {k for k, p in data["pairs"].items() if name in p["flags"]})
            self.assertEqual(data["counts"][name], len(keys))
        for row in doc["pairs"]:
            pair = data["pairs"][row["start"]["key"]]
            for arm in ("applied", "withheld"):
                for i, step in zip(pair[arm], row[arm]["steps"], strict=True):
                    shown = data["steps"][i]
                    self.assertEqual(shown, {k: step[k] for k in shown})
                    self.assertIsInstance(shown["deliveries"][0][2], int)

    def test_automatic_and_manual_recovery_have_different_labels(self):
        auto = unpack(report.render(small("leave", sync="earlier")))
        self.assertEqual(auto["sync"], "earlier")
        self.assertTrue(auto["steps"][auto["pairs"][report.EXAMPLE]["applied"][2]]["automatic"])
        early = unpack(report.render(small("verify", receipts="early")))
        self.assertEqual(early["receiptDay"], 1)
        self.assertEqual(early["counts"]["lost"], 0)
        self.assertEqual(early["counts"]["recurrence"], 0)
        self.assertTrue(early["steps"][early["pairs"][report.EXAMPLE]["applied"][2]]["reverted"])
        self.assertEqual(unpack(report.render(small("rollback")))["counts"]["peer_damaged"], 1)

    def test_report_omits_untrusted_reply_and_escapes_embedded_data(self):
        reply = "</script><img src=x>&"
        doc = study.run(actor=lambda _: reply, cohort={"case": report.EXAMPLE}, cold=False)
        html = report.render(study.inspect(doc), "en")
        self.assertNotRegex(html, r"[\u4e00-\u9fff]")
        self.assertNotIn("img src", html)
        self.assertNotIn("innerHTML", html)
        self.assertTrue(all(not s["valid"] and "action" not in s for s in unpack(html)["steps"]))
        for tag in ("style", "script"):
            body = re.search(f"<{tag}>(.*?)</{tag}>", html, re.S)[1]
            self.assertIn(f"{tag}-src 'sha256-{report._digest(body)}'", html)
        doc["pairs"][0]["start"]["key"] = reply
        page = report.render(doc)
        self.assertIn("保留写入", page)
        self.assertNotIn(reply, page)
        self.assertIn(reply, unpack(page)["pairs"])

    def test_file_replay_rejects_an_altered_job_and_never_overwrites(self):
        with TemporaryDirectory() as folder:
            source = Path(folder, "run.json")
            target = Path(folder, "site", "report.html")
            doc = small()
            source.write_text(json.dumps(doc), encoding="utf8")
            report.build(target, source, "en")
            original = target.read_text(encoding="utf8")
            self.assertIn('<html lang="en">', original)
            with self.assertRaises(FileExistsError):
                report.build(target, source)
            self.assertEqual(target.read_text(encoding="utf8"), original)
            doc["pairs"][0]["applied"]["steps"][0]["deliveries"][0][2] = "Cedar"
            source.write_text(json.dumps(doc), encoding="utf8")
            failed = Path(folder, "bad.html")
            with self.assertRaises(ValueError):
                report.build(failed, source)
            self.assertFalse(failed.exists())

    def test_cli_selects_the_right_default_and_run_options(self):
        args = ["followup_report.py", "out.html", "--lang", "en", "--run", "sample.json"]
        with patch("sys.argv", args), patch.object(report, "build") as build:
            report.main()
            build.assert_called_once_with(Path("out.html"), Path("sample.json"), "en")
        with TemporaryDirectory() as folder:
            target = Path(folder, "out.html")
            with patch.object(study, "run", return_value=small()) as run:
                report.build(target)
                run.assert_called_once_with(policy="once")
            self.assertIn('<html lang="zh-CN">', target.read_text(encoding="utf8"))


if __name__ == "__main__":
    unittest.main()
