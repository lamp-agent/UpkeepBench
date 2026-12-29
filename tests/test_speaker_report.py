"""Check the two wording directions, eligibility and repeated runs without a model."""

import json
import re
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts import speaker_report as report
from upkeepbench.memory import reference
from upkeepbench.memory.variation import archive, cross, pairs


def unpack(page):
    return json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])


class SpeakerReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store = reference.Simulator()
        cls.panel = cross.prepare(store)
        cls.traces, records = cross.evaluate(store, cls.panel, actor=pairs.actor("wait_first"))
        cls.result = cross.summary(cls.panel, cls.traces, records)
        cls.page = report.render({"wait_first": cls.result}, {"wait_first": cls.traces}, "simulated")
        cls.data = unpack(cls.page)

    def test_reconstructs_exact_order_and_replies_in_every_cell(self):
        lines = self.data["lines"]
        self.assertEqual(len(lines), 16)
        for cell, panel in self.panel.items():
            for tag, start in panel.items():
                b = self.data["batches"][tag]

                def message(i):
                    role, *texts = lines[i]
                    return "".join(t for t, _ in texts[int(cell[role])])

                actual = [b["members"][lines[i][0]] + ": " + message(i) for i in b["order"]]
                self.assertEqual(actual, start.view["pending"])
                for i, m, t in zip(b["replies"], start.case["members"], start.targets, strict=True):
                    self.assertEqual(message(i), m["updates"][m["options"].index(t)])

    def test_filters_equal_actual_cross_comparisons(self):
        policy = self.data["controllers"]["wait_first"]
        self.assertEqual(len(policy["groups"]), 8)
        self.assertEqual(policy["repeat"]["same_input"], 288)
        self.assertEqual(len(policy["decisions"]), 576)
        for row in cross.contrasts(self.panel, self.traces):
            key = "/".join(row[k] for k in ("repeat", "changed_role", "measured_wording"))
            group = policy["groups"][key]
            self.assertEqual(group["cells"], [row["left"], row["right"]])
            self.assertEqual((group["counts"]["pairs"], group["counts"]["healthy"]), (72, 24))
            for field, tags in group["filters"].items():
                self.assertEqual(row["occurrence"] in tags, row[field])
                self.assertEqual(len(tags), group["counts"][field])
        focus = policy["groups"]["first/colleague/retold"]
        self.assertEqual(focus["cells"], ["10", "11"])
        self.assertEqual(focus["counts"]["changed"], 0)
        self.assertEqual(focus["counts"]["damage_both"], 12)

    def test_offset_run_shows_the_keyword_rule_in_both_languages(self):
        traces, records = cross.evaluate(reference.Simulator(), self.panel, actor=pairs.actor("offset"))
        result = cross.summary(self.panel, traces, records)
        for lang, label in (("en", "Rule · Keyword position"), ("zh", "规则 · 关键词位置")):
            with self.subTest(lang=lang):
                page = report.render({"offset": result}, {"offset": traces}, "simulated", lang)
                policy = unpack(page)["controllers"]["offset"]
                self.assertEqual(policy["label"], label)
                self.assertIn("40", policy["info"])
                self.assertEqual(len(policy["decisions"]), 576)

    def test_distinguishes_held_values_damage_and_repetition(self):
        traces = deepcopy(self.traces)
        tag = self.data["defaultBatch"]
        self.assertEqual(tag, "invoices-1111-after-none")
        left = cross.episode("first", "10", tag)
        right = cross.episode("first", "11", tag)
        self.assertEqual(traces[left]["initial"][0], traces[left]["targets"][0])
        traces[left].update(
            installed=traces[left]["initial"], actions=["pause"], paused=True, released=False
        )
        traces[right]["installed"][0] = "Birch"
        result = cross.summary(self.panel, traces, {})
        words = self.data["words"]
        policy = report._controller(self.panel, traces, result, "wait_first", words)
        first = policy["groups"]["first/colleague/retold"]["filters"]
        self.assertIn(tag, first["new_damage"])
        self.assertIn(tag, first["paused_either"])
        self.assertNotIn(tag, policy["groups"]["repeat/colleague/retold"]["filters"]["new_damage"])
        self.assertFalse(policy["decisions"][left]["released"])
        self.assertGreater(policy["repeat"]["settings_changed"], 0)
        self.assertGreater(policy["repeat"]["actions_changed"], 0)

    def test_bilingual_page_escapes_archive_data_and_pins_inline_assets(self):
        batches, lines = report._history(self.panel)
        specimen = "</script><img src=x>&"
        lines[0][1][0][0] = specimen
        with patch.object(report, "_history", return_value=(batches, lines)):
            page = report.render(
                {"wait_first": self.result}, {"wait_first": self.traces}, "recorded", "en"
            )
        self.assertIn("Recorded storage", page)
        self.assertIn("模拟存储", self.page)
        self.assertNotRegex(page, r"[\u4e00-\u9fff]")
        self.assertNotIn("innerHTML", page)
        self.assertNotIn("<img", page)
        self.assertEqual(unpack(page)["lines"][0][1][0][0], specimen)
        self.assertIn("default-src 'none'", page)
        for tag in ("script", "style"):
            body = re.search(f"<{tag}>(.*?)</{tag}>", page, re.S)[1]
            self.assertIn(f"{tag}-src 'sha256-{report._digest(body)}'", page)

    def test_cli_routes_only_to_the_speaker_archive_and_never_overwrites(self):
        args = ["speaker_report.py", "speaker.html", "--run", "mine.json", "--lang", "en"]
        with patch("sys.argv", args), patch.object(report, "build") as build:
            report.main()
            build.assert_called_once_with(Path(args[1]), Path(args[3]), "en")
        doc = {"mode": "simulated"}
        source = MagicMock()
        source.read_bytes.return_value = json.dumps(doc).encode()
        target = MagicMock()
        target.open.side_effect = FileExistsError("kept")
        sample = ({"wait_first": self.result}, {"wait_first": self.traces}, None)
        with (
            patch.object(archive, "review", return_value=sample) as review,
            patch.object(archive, "inspect", return_value=sample) as inspect,
            patch.object(report, "render", return_value=self.page) as render,
        ):
            with self.assertRaises(FileExistsError):
                report.build(target, source, "en")
            inspect.assert_called_once_with(doc, cross)
            review.assert_not_called()
            render.assert_called_once_with(*sample[:2], "simulated", "en")
            target.open.assert_called_once_with("x", encoding="utf-8", newline="\n")
            with self.assertRaises(FileExistsError):
                report.build(target)
            review.assert_called_once_with(cross)
            render.assert_called_with(*sample[:2], "recorded", "zh")


if __name__ == "__main__":
    unittest.main()
