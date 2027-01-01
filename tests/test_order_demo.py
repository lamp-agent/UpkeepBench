"""The order examples expose actual evidence and preserve matched conditions."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from scripts import order_demo as demo
from upkeepbench.autonomy import study


def data(page):
    return json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])


class OrderDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Small control runs stand in for the page template only.
        cls.sample = {
            name: study.run(policy=rule, selection={"panel": "mail-digest"})
            for name, rule in (
                ("qwen", "leave"),
                ("granite", "hold"),
                ("selective", "selective"),
                ("prompted", "prompted"),
            )
        }

    def test_labels_do_not_change_the_source_or_the_selected_case(self):
        for lang in demo.LANGUAGES:
            document = data(demo.render(self.sample, lang))
            self.assertEqual(document["defaultCase"], demo.START)
            self.assertEqual(list(document["rules"]), list(self.sample))
            self.assertEqual(
                document["words"]["qwen"], demo.pilot_inventory.MODELS["qwen"]
            )
            self.assertEqual(self.sample["qwen"]["policy"], "leave")
            self.assertEqual(document["words"]["title"], demo.INTRO[lang]["title"])

    def test_delivery_filter_finds_matching_outputs_with_different_verdicts(self):
        d = data(demo.render(self.sample, "en"))
        leave = d["rules"]["qwen"]["entries"]
        selective = d["rules"]["selective"]["entries"]
        self.assertEqual(
            sum("delivery_only" in row["flags"] for row in leave.values()), 4
        )
        self.assertFalse(
            any("delivery_only" in row["flags"] for row in selective.values())
        )
        self.assertIn("delivery_only", leave[demo.START]["flags"])
        before, after = (
            rule[demo.START]["episodes"]["ordinary"] for rule in (leave, selective)
        )
        self.assertFalse(before["passed"])
        self.assertTrue(after["passed"])
        a, b = (d["steps"][record["steps"][0]] for record in (before, after))
        self.assertEqual(a["receipt"], b["receipt"])
        self.assertEqual(a["lookups"], [])
        self.assertEqual(b["lookups"], [["read", "domain"]])

    def test_published_shortcuts_open_verified_jobs_and_matching_lookups(self):
        for filename in demo.LANGUAGES.values():
            d = data((demo.ROOT / "examples" / filename).read_text(encoding="utf8"))
            self.assertEqual(len(d["examples"]), len(demo.EXAMPLES))
            for policy, key, cue, day, _ in d["examples"]:
                comparison = d["rules"][policy]["entries"][key]["episodes"][cue]
                self.assertIn(day, d["days"])
                self.assertIn("passed", comparison)
            entries = d["rules"]["large"]["entries"]
            self.assertEqual(sum("damage" in r["flags"] for r in entries.values()), 33)
            self.assertEqual(
                sum("confirmed_damage" in r["flags"] for r in entries.values()), 11
            )
            quiet = entries["quiet-hours/drift-a/0/standard"]["episodes"]
            lost, fixed = (quiet[k] for k in ("ordinary", "explicit"))
            self.assertEqual(d["steps"][lost["final"]]["output"]["alerts"], [])
            self.assertEqual(len(d["steps"][fixed["final"]]["output"]["alerts"]), 3)
            self.assertTrue(fixed["passed"])
            other = entries["quiet-hours/unchanged/0/standard"]["episodes"]
            self.assertTrue(other["ordinary"]["passed"])
            changed = d["steps"][other["explicit"]["steps"][0]]
            self.assertEqual(changed["lookups"], [["read", "mute"]])
            self.assertEqual(changed["after"], "bundle")
            self.assertTrue(changed["new_damage"])
            outline = entries["document-outline/authorized/0/standard"]["episodes"][
                "explicit"
            ]
            self.assertEqual(
                d["steps"][outline["steps"][1]]["lookups"], [["read", "full"]]
            )
            self.assertFalse(d["steps"][outline["final"]]["correct"])

    def test_unknown_example_does_not_generate_an_unusable_link(self):
        row = self.sample["qwen"]
        with self.assertRaisesRegex(ValueError, "unknown order example"):
            demo.autonomy_report.render(
                [row],
                names=["qwen"],
                examples=[("qwen", demo.START, "explicit", 31, "No such day")],
            )

    def test_absent_or_partial_recording_cannot_be_a_demo(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, "needs the Qwen"):
                demo.load(root)
            (root / "autonomy-v0.16/qwen").mkdir(parents=True)
            with self.assertRaises(demo.pilot_inventory.Missing):
                demo.load(root)

    def test_existing_example_is_preserved(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            redirect_stderr(io.StringIO()),
            patch.object(demo, "load") as load,
        ):
            path = Path(folder, "orders.zh-CN.html")
            path.write_bytes(b"preserve")
            self.assertEqual(demo.main(["--out", folder]), 2)
            load.assert_not_called()
            self.assertEqual(path.read_bytes(), b"preserve")
            self.assertFalse(Path(folder, "orders.html").exists())
