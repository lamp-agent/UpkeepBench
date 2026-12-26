"""Audit displayed wording pairs without a model or a browser."""

import json
import re
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts import variation_report as report
from upkeepbench.memory import reference
from upkeepbench.memory.variation import archive, pairs, trial


def unpack(page):
    return json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])


class VariationReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store = reference.Simulator()
        cls.panels = pairs.prepare(store)
        cls.traces, cls.results = {}, {}
        for name in pairs.POLICIES:
            arms, _, _ = trial.evaluate(store, cls.panels, actor=pairs.actor(name))
            cls.traces[name] = arms
            cls.results[name] = {"wording": trial.contrast(arms["original"], arms["retold"])}
        cls.page = report.render(cls.results, cls.traces, "simulated")
        cls.data = unpack(cls.page)

    def test_highlighting_preserves_every_utterance_and_reply(self):
        self.assertEqual(len(self.data["sentences"]), 16)
        for i, arm in enumerate(trial.ARMS):

            def line(index):
                sentence = self.data["sentences"][index]
                return "".join(text for text, _ in sentence[i + 2])

            for start in self.panels[arm][0]:
                batch = self.data["batches"][start.tag]
                actual = [self.data["sentences"][n][0] + ": " + line(n) for n in batch["lines"]]
                self.assertEqual(actual, start.view["pending"])
                for n, m, value in zip(
                    batch["answers"], start.case["members"], start.targets, strict=True
                ):
                    self.assertEqual(line(n), m["updates"][m["options"].index(value)])

    def test_filter_membership_matches_paired_counts_on_each_revision(self):
        for name, controller in self.data["controllers"].items():
            self.assertNotIn("repeat", controller)
            for side in ("before", "after"):
                items = [
                    v
                    for k, v in controller["decisions"].items()
                    if self.data["batches"][k]["side"] == side
                ]
                counts = Counter(v["outcome"] for v in items)
                summary = self.results[name]["wording"][side]
                for key in ("left_only", "right_only", "both", "neither"):
                    self.assertEqual(counts[key], summary[key])
                self.assertEqual(len(items), summary["batches"])
                self.assertEqual(sum(v["changed"] for v in items), summary["first_changed"])
        for key in ("policy", "side", "direction", "batch", "next", "prev", "empty"):
            self.assertIn(f'id="{key}"', self.page)
        self.assertIn("location.hash", self.page)

    def test_direct_release_values_and_cost_both_matter(self):
        tag = "invoices-1000-before-none"
        item = self.data["controllers"]["wait_first"]["decisions"][tag]
        self.assertEqual(item["outcome"], "left_only")
        batch = self.data["batches"][tag]
        self.assertEqual(batch["initial"][0], batch["targets"][0])
        self.assertNotEqual(item["arms"][1]["installed"][0], batch["targets"][0])
        original = self.traces["wait_first"]["retold"][tag]
        changed = dict(original, installed=batch["targets"], resolved=True, efficient=False)
        pair = report._pair(original, changed)
        self.assertTrue(pair["changed"])
        self.assertEqual(pair["outcome"], "neither")
        self.assertEqual(pair["arms"][1]["status"], "extra")

    def test_repeat_only_when_supplied_and_safe_english_output(self):
        results = deepcopy(self.results)
        results["wait_first"]["repeat"] = results["wait_first"]["wording"]
        specimen = "</script><img src=x> {script} &"
        batches, sentences = report._messages()
        sentences[0][2][0][0] = specimen
        with patch.object(report, "_messages", return_value=(batches, sentences)):
            page = report.render(results, self.traces, "recorded", lang="en")
        data = unpack(page)
        self.assertEqual(data["controllers"]["wait_first"]["repeat"], results["wait_first"]["repeat"])
        self.assertNotIn("repeat", data["controllers"]["offset"])
        self.assertIn("Recorded storage", page)
        self.assertIn("模拟存储", self.page)
        self.assertNotRegex(page, r"[\u4e00-\u9fff]")
        self.assertNotIn("<img", page)
        self.assertNotIn("innerHTML", page)
        self.assertEqual(data["sentences"][0][2][0][0], specimen)
        for tag in ("script", "style"):
            body = re.search(f"<{tag}>(.*?)</{tag}>", page, re.S)[1]
            self.assertIn(f"{tag}-src 'sha256-{report._digest(body)}'", page)

    def test_cli_and_archive_selection_use_exclusive_creation(self):
        args = ["variation_report.py", "report.html", "--run", "mine.json", "--lang", "en"]
        with patch("sys.argv", args), patch.object(report, "build") as build:
            report.main()
            build.assert_called_once_with(Path(args[1]), Path(args[3]), "en")
        source = MagicMock()
        source.read_bytes.return_value = b'{"mode":"simulated"}'
        target = MagicMock()
        target.open.side_effect = FileExistsError("kept")
        verified = self.results, self.traces, None
        with (
            patch.object(archive, "review", return_value=verified) as review,
            patch.object(archive, "inspect", return_value=verified) as inspect,
            patch.object(report, "render", return_value=self.page) as render,
        ):
            with self.assertRaises(FileExistsError):
                report.build(target, source, lang="en")
            inspect.assert_called_once_with({"mode": "simulated"})
            review.assert_not_called()
            render.assert_called_once_with(self.results, self.traces, "simulated", "en")
            target.open.assert_called_once_with("x", encoding="utf-8", newline="\n")
            with self.assertRaises(FileExistsError):
                report.build(target)
            review.assert_called_once_with()
            render.assert_called_with(self.results, self.traces, "recorded", "zh")


if __name__ == "__main__":
    unittest.main()
