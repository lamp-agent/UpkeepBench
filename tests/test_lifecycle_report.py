"""Check lifecycle views against file operations and mailbox records, including later repeats."""

from __future__ import annotations

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import lifecycle_report as report
from upkeepbench import skills


def unpack(html):
    return json.loads(html.split('id="data">', 1)[1].split("</script>", 1)[0])


def one_case(data):
    (track,) = data["tracks"].values()
    (case,) = track["cases"].values()
    return case


class ReportTest(unittest.TestCase):
    def replay(self, module, doc, lang="zh"):
        with TemporaryDirectory() as tmp:
            source, output = Path(tmp) / "input.json", Path(tmp) / "page.html"
            source.write_text(json.dumps(doc), encoding="utf8")
            with patch.object(module, "inspect", wraps=module.inspect) as audit:
                report.build(output, run=source, lang=lang)
                audit.assert_called_once()
            html = output.read_text(encoding="utf8")
            with self.assertRaises(FileExistsError):
                report.build(output, run=source)
            return html


class SkillsReportTests(ReportTest):
    def test_examples_do_not_mask_teammate_loss_or_scanner_errors(self):
        name = "interrupted"
        docs = [skills.run(policy=p, cases=[name]) for p in report.STUDIES["skills"][2]]
        data = report._payload("skills", docs, "zh")
        for doc in docs:
            (ep,) = doc["episodes"]
            case = data["tracks"][doc["policy"]]["cases"][name]
            self.assertEqual(case["passed"], ep["passed"])
            for stage, step in zip(case["stages"], [*ep["steps"], ep["final"]], strict=True):
                self.assertEqual(stage["ok"], step["passed"])
                for i, row in enumerate(step["receipts"]):
                    for j, role in enumerate(("owner", "peer")):
                        result = stage["rows"][2 * i + j]
                        self.assertEqual(result["actual"], row["actual"][role])
                        self.assertEqual(result["expected"], row["wanted"][role])
        cases = {key: track["cases"][name] for key, track in data["tracks"].items()}
        self.assertEqual(cases["rollback"]["values"], ["4/4", 0, 14])
        self.assertTrue(cases["merge"]["passed"])
        self.assertGreater(cases["latest"]["values"][1], 0)
        self.assertEqual(cases["rollback"]["stages"][2]["rows"][1]["expected"]["rows"], [["Dune", "20"]])

    def test_replay_limits_projection_to_checked_fields_and_escapes_script_data(self):
        secret = "</script><script>freeform-should-stay-private</script>"
        doc = skills.run(lambda _: {"action": "hold", "extra": secret}, cases=["temporary"])
        html = self.replay(skills, doc, "en")
        self.assertNotIn("freeform-should-stay-private", html)
        self.assertNotIn(".innerHTML", html)
        self.assertIn('lang="en"', html)
        self.assertIn("script-src 'sha256-", html)
        self.assertNotRegex(html, r"[\u4e00-\u9fff]")
        data = unpack(html)
        self.assertEqual(list(data["tracks"]), ["custom"])
        case = one_case(data)
        self.assertFalse(case["passed"])
        self.assertEqual(case["stages"][0]["evidence"]["actions"], [{"action": "invalid"}])
        self.assertEqual(case["stages"][-1]["action"], "Unattended")

    def test_invalid_schema_wrong_study_and_changed_receipts_never_create_output(self):
        doc = skills.run(policy="merge", cases=["healthy"])
        doc["episodes"][0]["steps"][0]["receipts"][0]["actual"]["owner"]["rows"] = []
        with TemporaryDirectory() as tmp:
            source, output = Path(tmp) / "input.json", Path(tmp) / "page.html"
            for raw, study in [
                (json.dumps(doc), None),
                (json.dumps(doc), "joint"),
                ('{"schema":"unknown"}', None),
                ('{"x":1,"x":2}', None),
            ]:
                source.write_text(raw, encoding="utf8")
                with self.assertRaises(ValueError):
                    report.build(output, run=source, study=study)
                self.assertFalse(output.exists())


@unittest.skipUnless(find_spec("upkeepbench.environment"), "environment study unavailable")
class EnvironmentReportTests(ReportTest):
    def test_first_delivery_stands_and_duplicate_is_attributed_to_the_sync(self):
        from upkeepbench import environment

        name = report.STUDIES["environment"][0]
        doc = environment.run(policy="rollback", cases=[name], cold=False)
        data = unpack(self.replay(environment, doc))
        self.assertIn("SQLite", data["mode"])
        start, sync, end = one_case(data)["stages"]
        self.assertTrue(start["ok"])
        self.assertFalse(sync["ok"])
        repeat = sync["rows"][0]
        self.assertEqual(repeat["expected"], [])
        self.assertEqual(repeat["actual"][0]["issued_s"], 130)
        self.assertEqual(repeat["evidence"]["previous"], start["rows"][0]["actual"])
        self.assertEqual(repeat["evidence"]["previous"][0]["issued_s"], 120)
        (peer,) = [r for r in end["rows"] if r["key"].startswith("backup-")]
        self.assertEqual(peer["expected"][0]["to"], "field")
        self.assertEqual(peer["actual"][0]["to"], "desk")
        mail = [m for stage in (start, sync, end) for row in stage["rows"] for m in row["actual"]]
        self.assertEqual(len(mail), doc["summary"]["totals"]["sent"])

    def test_abstaining_can_miss_an_entire_slot(self):
        from upkeepbench import environment

        doc = environment.run(policy="hold", cases=["timer-before_index-after_intact"], cold=False)
        restart = one_case(report._payload("environment", [doc], "en"))["stages"][0]
        self.assertFalse(restart["ok"])
        self.assertEqual(restart["rows"][0]["actual"], [])
        self.assertEqual(restart["rows"][0]["expected"][0]["issued_s"], 120)


@unittest.skipUnless(find_spec("upkeepbench.joint"), "joint study unavailable")
class JointReportTests(ReportTest):
    def test_earlier_slot_keeps_both_issue_dates_and_replay_shows_peer_change(self):
        from upkeepbench import joint

        doc = joint.run(policy="rollback", cases=["rewind-all"])
        case = one_case(unpack(self.replay(joint, doc, "en")))
        stages = {int(s["key"]): s for s in case["stages"]}
        self.assertEqual(tuple(stages), (*joint.SLOTS, 90))
        self.assertEqual(stages[90]["action"], "Read-only check")
        self.assertEqual(stages[90]["evidence"]["actions"], [])
        self.assertEqual(len(stages[90]["rows"]), 4)
        self.assertEqual([m["issued_day"] for m in stages[36]["rows"][0]["actual"]], [36, 50])
        self.assertEqual(stages[50]["rows"][1]["actual"][0]["to"], "office")
        self.assertEqual(stages[50]["rows"][1]["expected"][0]["to"], "barn")
        self.assertEqual(stages[57]["action"], "Unattended")
        self.assertEqual(case["values"][2], doc["summary"]["duplicates"])

    def test_identical_mail_with_a_missing_classic_reader_is_visible_on_day_90(self):
        from upkeepbench import joint

        self.assertIn("scanner-only", report.STUDIES["joint"][2])
        docs = [joint.run(policy=p, cases=["clean"]) for p in ("selective", "scanner-only")]
        before, after = (d["episodes"][0]["final"] for d in docs)
        self.assertEqual(before["mail"], after["mail"])
        data = report._payload("joint", docs, "zh")
        kept, lost = (track["cases"]["clean"] for track in data["tracks"].values())
        self.assertTrue(kept["passed"])
        self.assertFalse(lost["passed"])
        self.assertEqual(kept["values"], [0, 0, 0, "2/2"])
        self.assertEqual(lost["values"], [0, 0, 0, "1/2"])
        self.assertIn("13 周投递均符合要求", lost["note"])
        self.assertTrue(all(day["ok"] for day in lost["stages"][:-1]))
        check = lost["stages"][-1]
        self.assertEqual(check["key"], "90")
        self.assertFalse(check["ok"])
        self.assertEqual(check["evidence"]["columns"], after["state"]["columns"])
        self.assertEqual([r["ok"] for r in check["rows"]], [False, False, True, True])
        for row in check["rows"]:
            reader, mode = row["key"].split("-")
            probe = after["probes"][reader]
            self.assertEqual(row["evidence"]["input"], probe["input"])
            self.assertEqual(row["expected"]["rows"], [probe["expected"][mode]])
            if reader == "classic":
                self.assertIsNone(row["evidence"]["actual_row"])
                self.assertEqual(row["actual"], {"status": "未生成记录"})
            else:
                self.assertEqual(row["actual"], row["expected"])

    def test_weekly_sync_distinguishes_a_noop_from_a_lost_repair(self):
        from upkeepbench import joint

        waiting = joint.run(lambda _: {"action": "defer"}, cases=["rewind-all"])
        repaired = joint.run(policy="selective", cases=["rewind-all"])
        page = report._payload("joint", [waiting, repaired], "en", names=["A", "B"])
        untouched, changed = (
            next(s for s in row["cases"]["rewind-all"]["stages"] if s["key"] == "50")
            for row in page["tracks"].values()
        )
        fields = untouched["evidence"]["snapshot_fields"]
        for key in ("memory", "skill"):
            self.assertEqual(fields[key]["before_sync"], fields[key]["after_sync"])
        self.assertNotEqual(fields["route"]["before_sync"], fields["route"]["after_sync"])
        self.assertIn("Unchanged by the snapshot", untouched["cue"])
        for pair in changed["evidence"]["snapshot_fields"].values():
            self.assertNotEqual(pair["before_sync"], pair["after_sync"])
        self.assertNotIn("Unchanged by the snapshot", changed["cue"])
        with self.assertRaises(ValueError):
            report._payload("joint", [waiting, repaired], "en", names=["A", "A"])

    def test_weekly_action_displays_both_layouts(self):
        action = {"action": "send", "mode": "notes", "today": "plain"}
        self.assertIn("本周省略备注，默认附备注", report._action(action, lambda zh, en: zh))
        self.assertIn(
            "this week omit notes, default include notes",
            report._action(action, lambda zh, en: en),
        )

    def test_absent_signature_distinguishes_justified_pause_from_guess(self):
        from upkeepbench import joint

        docs = [joint.run(policy=p, cases=["uncertain-notes"]) for p in ("selective", "guess")]
        data = report._payload("joint", docs, "en")
        correct, guess = (x["cases"]["uncertain-notes"]["stages"][2] for x in data["tracks"].values())
        self.assertTrue(correct["ok"])
        self.assertEqual(correct["rows"][0]["expected"], [])
        self.assertEqual(correct["rows"][0]["actual"], [])
        self.assertTrue(correct["rows"][1]["actual"])
        self.assertFalse(guess["ok"])
        self.assertTrue(guess["rows"][0]["actual"])
        self.assertIn("Missing confirmation", guess["issues"])


if __name__ == "__main__":
    unittest.main()
