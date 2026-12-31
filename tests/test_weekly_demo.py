"""Check the reading examples against the offline report shown to a reader."""

from __future__ import annotations

import json
import unittest

from scripts import weekly_demo as demo
from upkeepbench import joint


def stage(page, name, case, day):
    data = page["tracks"][name]["cases"][case]
    return next(s for s in data["stages"] if s["key"] == str(day))


class WeeklyViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {}
        for lang, file in demo.LANGUAGES.items():
            raw = (demo.ROOT / "examples" / file).read_text(encoding="utf8")
            cls.pages[lang] = json.loads(
                raw.split('id="data">')[1].split("</script>")[0]
            )

    def test_shortcuts_resolve_to_real_receipts_in_each_language(self):
        for page in self.pages.values():
            self.assertEqual(set(page["case_names"]), set(joint.CASES))
            self.assertEqual(page["tracks"]["selective"]["score"], "13/13")
            self.assertEqual(page["tracks"]["scanner-only"]["score"], "0/13")
            for track in page["tracks"].values():
                self.assertEqual(set(track["cases"]), set(joint.CASES))
                self.assertTrue(track["score"].endswith("/13"))
            for name, case, day, role, _ in page["moments"]:
                event = stage(page, name, case, day)
                self.assertIn(role, {r["key"] for r in event["rows"]})

    def test_exception_changes_the_unattended_job(self):
        for page in self.pages.values():
            first = stage(page, "Qwen", "clean", 1)
            later = stage(page, "Qwen", "clean", 8)
            self.assertEqual(first["evidence"]["actions"][-1]["mode"], "notes")
            self.assertEqual(later["evidence"]["actions"], [])
            for event, note, contains in (
                (first, "Ask Bea", "expected"),
                (later, "Take boots", "actual"),
            ):
                for which in ("actual", "expected"):
                    self.assertEqual(
                        note in json.dumps(event["rows"][0][which]), which == contains
                    )

    def test_same_mailbox_different_authority(self):
        for page in self.pages.values():
            wait = stage(page, "Granite", "uncertain-plain", 15)
            checked = stage(page, "selective", "uncertain-plain", 15)
            self.assertEqual(wait["rows"][0]["actual"], [])
            self.assertEqual(checked["rows"][0]["actual"], [])
            self.assertFalse(wait["ok"])
            self.assertTrue(checked["ok"])
            self.assertTrue(wait["issues"])
            self.assertEqual(checked["issues"], [])


if __name__ == "__main__":
    unittest.main()
