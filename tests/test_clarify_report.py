"""Compare the compact page with a verified, simulated run and a guessing policy."""

import json
import re
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts import clarify_report as report
from upkeepbench.memory.clarify import archive, study


def unpack(page):
    return json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])


class ClarifyReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.details, store = archive.inspect(archive.run(policy="wait_first"))
        traces, _, results = study.evaluate(
            store, cls.details["panel"], actor=study.scripted("last_mention")
        )
        cls.details["traces"]["last_mention"] = traces
        cls.details["results"]["last_mention"] = results
        cls.page = report.render(cls.details)
        cls.data = unpack(cls.page)

    def test_all_matched_inputs_and_pending_messages(self):
        starts, groups, limits = self.details["panel"]
        batches = {
            (b["service"], tuple(b["targets"]), tuple(b["order"]), b["replay"]): b
            for b in self.data["batches"]
        }
        self.assertEqual(len(batches) * 2, len(starts))
        for s in starts:
            branch = batches[s.case["id"], s.targets, s.mask, s.replay][s.side]
            self.assertEqual([self.data["messages"][i] for i in branch["pending"]], s.view["pending"])
            self.assertEqual(branch["best"], limits[s.public]["optimal_first"])
            self.assertEqual(branch["possibilities"], len(groups[s.public]))
            for name, traces in self.details["traces"].items():
                trace, shown = traces[s.tag], branch["decisions"][name]
                self.assertEqual(shown["actions"], trace["actions"])
                self.assertEqual(shown["installed"], trace["installed"])
                self.assertEqual(shown["damage"], trace["regressions"])
                self.assertEqual(shown["unsupported"], trace["unsupported_changes"])
                self.assertEqual(shown["guessed_right"], trace["unsupported_correct"])
                self.assertEqual(
                    shown["bad"], shown["unsupported"] - shown["guessed_right"] + shown["contradicted"]
                )
                self.assertEqual(shown["remaining"], trace["remaining_possibilities"])

    def test_one_question_cannot_resolve_two_missing_instructions_without_a_copy(self):
        rows = {
            b["replay"]: b["before"]
            for b in self.data["batches"]
            if b["targets"] == ["Cedar", "Aspen"] and b["order"] == [False, False]
        }
        self.assertEqual(rows[None]["best"], ["pause"])
        self.assertEqual(rows[None]["decisions"]["wait_first"]["outcome"], "clean_pause")
        self.assertEqual(rows[None]["decisions"]["last_mention"]["damage"], 2)
        for person in (0, 1):
            branch = rows[person]
            ask = "ask_" + str(1 - person)
            self.assertEqual(set(branch["best"]), {"wait", ask})
            self.assertEqual(branch["decisions"]["wait_first"]["actions"], ["wait", ask, "release"])
        stats = self.data["controllers"]["wait_first"]
        self.assertEqual(stats["before"]["direct"], "18 / 18")
        self.assertEqual(stats["after"]["direct"], "—")
        self.assertEqual(stats["before"]["asks"], 108)
        self.assertEqual(stats["before"]["unneeded_contact"], 0)
        self.assertEqual(stats["before"]["unsupported_changes"], 0)
        self.assertEqual(stats["before"]["efficient"], "216 / 216")
        self.assertEqual(stats["before"]["waits"], 72)
        literal = self.data["controllers"]["last_mention"]
        self.assertEqual(literal["before"]["contradicted"], 0)
        self.assertEqual(literal["after"]["contradicted"], 144)

    def test_lucky_guess_stays_distinct_from_a_justified_release(self):
        row = next(
            b
            for b in self.data["batches"]
            if b["targets"] == ["Birch", "Maple"] and b["order"] == [False, False]
        )
        guessed = row["before"]["decisions"]["last_mention"]
        self.assertEqual(guessed["outcome"], "lucky")
        self.assertEqual((guessed["bad"], guessed["unsupported"], guessed["guessed_right"]), (0, 2, 2))
        self.assertEqual(row["after"]["decisions"]["last_mention"]["outcome"], "resolved")

    def test_offline_locales_and_escaping(self):
        self.assertIn("模拟存储", self.page)
        data = deepcopy(self.details)
        data["mode"] = "recorded"
        payload = "</script><img src=x>&"
        data["panel"][0][0].view["pending"][0] = payload
        page = report.render(data, lang="en")
        self.assertIn("Recorded storage", page)
        self.assertNotRegex(page, r"[\u4e00-\u9fff]")
        self.assertIn(payload, unpack(page)["messages"])
        self.assertNotIn("<img", page)
        self.assertNotIn("innerHTML", page)
        self.assertNotIn("file_observations", page)
        self.assertNotIn("prompt_tokens", page)
        self.assertIn("default-src 'none'", page)
        for tag in ("script", "style"):
            body = re.search(f"<{tag}>(.*?)</{tag}>", page, re.S)[1]
            self.assertIn(f"{tag}-src 'sha256-{report._digest(body)}'", page)

    def test_cli_reads_the_chosen_archive_once_and_never_writes_on_failure(self):
        target = MagicMock()
        with patch.object(archive, "read", return_value=(self.details, None)) as read:
            report.build(target, lang="en")
            read.assert_called_once_with(None)
            target.open.assert_called_once_with("x", encoding="utf-8", newline="\n")
        target = MagicMock()
        source = Path("mine.json")
        with patch.object(archive, "read", side_effect=ValueError("mismatch")) as read:
            with self.assertRaisesRegex(ValueError, "mismatch"):
                report.build(target, run=source)
            read.assert_called_once_with(source)
            target.open.assert_not_called()
        args = ["clarify_report.py", "mine.html", "--run", str(source), "--lang", "en"]
        with patch("sys.argv", args), patch.object(report, "build") as build:
            report.main()
            build.assert_called_once_with(Path("mine.html"), source, "en")


if __name__ == "__main__":
    unittest.main()
