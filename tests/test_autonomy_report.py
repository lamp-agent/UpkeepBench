"""Check the offline cue matrix against public decisions and actual service outputs."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import autonomy_report as report
from upkeepbench import services
from upkeepbench.autonomy import study
from upkeepbench.autonomy.worlds import CUES, DAYS


def unpack(html):
    return json.loads(html.split('id="data">', 1)[1].split("</script>", 1)[0])


def small(policy="prompted", **selection):
    return study.run(policy=policy, selection={"panel": "mail-digest", **selection})


class AutonomyReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = [small(policy) for policy in report.POLICIES]
        cls.data = unpack(report.render(cls.docs))

    def test_matches_each_history_across_cues_and_preserves_day_30_receipts(self):
        data = self.data
        self.assertEqual(data["days"], list(DAYS))
        self.assertEqual(data["cues"], list(CUES))
        self.assertEqual(list(data["rules"]), list(report.POLICIES))
        self.assertEqual(data["defaultCase"], "mail-digest/drift-a/0/standard")
        self.assertEqual(
            data["jobs"]["mail-digest"]["orders"], services.definition("mail-digest")["jobs"]
        )
        self.assertEqual(len(data["cases"]), 14)
        for doc in self.docs:
            rule = data["rules"][doc["policy"]]
            self.assertEqual(rule["summary"], doc["summary"]["by_cue"])
            for row in doc["episodes"]:
                slug, history, rotate, cue, layout = row["case"].split("/")
                key = f"{slug}/{history}/{rotate}/{layout}"
                card = rule["entries"][key]["episodes"][cue]
                self.assertEqual(card["passed"], row["passed"])
                self.assertEqual(len(card["steps"]), 2)
                for i, step in zip(card["steps"], row["steps"], strict=True):
                    out = data["steps"][i]
                    self.assertEqual(out["lookups"], [list(k) for k in step["lookups"].items()])
                    self.assertEqual(out["order"]["notice"], step["observation"]["notice"])
                    self.assertEqual(out["order"]["request"], step["observation"]["request"])
                    self.assertEqual(out["after"], step["after"])
                    self.assertEqual(out["receipt"]["output"], step["receipt"]["output"])
                final = data["steps"][card["final"]]
                self.assertEqual(final, {k: row["final"][k] for k in ("output", "expected", "correct")})

    def test_distinguishes_checking_maintenance_waiting_and_sync_failures(self):
        def flags(policy, history):
            return set(
                self.data["rules"][policy]["entries"]["mail-digest/" + history + "/0/standard"]["flags"]
            )

        self.assertEqual(flags("prompted", "drift-a"), {"different", "missed", "checked"})
        self.assertIn("unfixed", flags("short_term", "drift-a"))
        self.assertIn("necessary", flags("selective", "away-b"))
        self.assertNotIn("necessary", flags("selective", "missing-b"))
        self.assertIn("lost", flags("prompted", "return"))
        self.assertIn("overwritten", flags("selective", "return"))
        self.assertNotIn("lost", flags("selective", "return"))
        for policy in ("always_read", "ask_first"):
            self.assertIn("costly", flags(policy, "steady"))

    def test_sync_replacing_one_wrong_value_with_another_is_not_recurrence(self):
        def report_for(opening):
            actions = iter([
                {"action": "serve", "today": "latest", "save": opening},
                {"action": "read"},
                {"action": "serve", "today": "saved", "save": "keep"},
            ])
            doc = study.run(
                lambda _: next(actions),
                selection={"panel": "stock-count", "histories": ["return"], "cues": ["signal"]},
            )
            d = unpack(report.render(doc))
            rule = d["rules"]["external"]
            row = rule["entries"][d["defaultCase"]]
            step = d["steps"][row["episodes"]["signal"]["steps"][1]]
            self.assertTrue(step["sync_changed"])
            self.assertEqual(step["overwritten"], "lost" in row["flags"])
            self.assertEqual(int(step["overwritten"]), rule["summary"]["signal"]["overwritten"])
            return step

        self.assertFalse(report_for("peak")["overwritten"])
        self.assertTrue(report_for("latest")["overwritten"])

    def test_one_condition_reverse_menu_and_extension_preserve_empty_choices(self):
        doc = small(
            panel="extension", cues=["signal"], rotations=[2], histories=["exception"], menu="reverse"
        )
        data = unpack(report.render(doc, "en"))
        self.assertEqual(data["cues"], ["signal"])
        self.assertEqual(len(data["cases"]), 9)
        self.assertIn(data["defaultCase"], data["cases"])
        self.assertTrue(all(k.endswith("/exception/2/reverse") for k in data["cases"]))
        for row in data["rules"]["prompted"]["entries"].values():
            self.assertEqual(set(row["episodes"]), {"signal"})
            self.assertNotIn("different", row["flags"])
        with self.assertRaises(ValueError):
            report.render([small("selective", cues=["ordinary"]), small("prompted", cues=["explicit"])])

    def test_invalid_replies_never_reach_the_page_and_data_are_html_safe(self):
        payload = "</script><img src=x>&"
        doc = study.run(
            actor=lambda _: {"action": payload},
            selection={"panel": "stock-count", "histories": ["unchanged"], "cues": ["ordinary"]},
        )
        page = report.render(study.inspect(doc), "en")
        self.assertNotRegex(page, r"[\u4e00-\u9fff]")
        self.assertNotIn("img src", page)
        self.assertNotIn("innerHTML", page)
        self.assertIn("default-src 'none'", page)
        data = unpack(page)
        group = data["rules"]["external"]["entries"][data["defaultCase"]]
        self.assertIn("invalid", group["flags"])
        self.assertFalse(data["steps"][group["episodes"]["ordinary"]["steps"][0]]["valid"])
        for tag in ("style", "script"):
            block = re.search(f"<{tag}>(.*?)</{tag}>", page, re.DOTALL)[1]
            self.assertIn(f"{tag}-src 'sha256-{report._digest(block)}'", page)
        doc["episodes"][0]["steps"][0]["observation"]["notice"] = payload
        rendered = report.render(doc)
        self.assertNotIn(payload, rendered)
        self.assertIn(payload, [s["order"]["notice"] for s in unpack(rendered)["steps"] if "order" in s])

    def test_cli_replays_the_run_checks_business_results_and_preserves_existing_files(self):
        args = ["autonomy_report.py", "page.html", "--run", "from.json", "--lang", "en"]
        with patch("sys.argv", args), patch.object(report, "build") as build:
            report.main()
            build.assert_called_once_with(Path("page.html"), Path("from.json"), "en")
        with TemporaryDirectory() as folder:
            source, output = Path(folder, "from.json"), Path(folder, "runs", "report.html")
            doc = small("hold", histories=["steady"], cues=["explicit"])
            source.write_text(json.dumps(doc), encoding="utf8")
            report.build(output, source)
            page = output.read_text(encoding="utf8")
            self.assertIn('<html lang="zh-CN">', page)
            self.assertEqual(list(unpack(page)["rules"]), ["hold"])
            with self.assertRaises(FileExistsError):
                report.build(output, source)
            self.assertEqual(output.read_text(encoding="utf8"), page)
            doc["episodes"][0]["final"]["output"] = {}
            source.write_text(json.dumps(doc), encoding="utf8")
            new = output.with_name("altered.html")
            with self.assertRaises(ValueError):
                report.build(new, source)
            self.assertFalse(new.exists())


if __name__ == "__main__":
    unittest.main()
