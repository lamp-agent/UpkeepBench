"""The offline report displays the recorded evidence without executing upstream programs."""

import re
import unittest
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import incidents_report as report
from upkeepbench.incidents import snapshot, study
from upkeepbench.incidents.catalog import Incident


class IncidentsReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items, cls.document, ledger, cls.summary = study.load()
        cls.later = snapshot.check(cls.items, cls.document)
        cls.rows = ledger["observations"]
        cls.page = report.render(cls.items, cls.rows, cls.summary["totals"], cls.later)

    def test_compared_outputs_match_the_archive(self):
        totals = self.summary["totals"]
        self.assertEqual(self.page.count("<article "), totals["changes"])
        self.assertEqual(self.page.count('data-kind="incident"'), totals["incidents"])
        self.assertEqual(self.page.count('data-kind="control"'), totals["controls"])
        self.assertEqual(self.page.count('class="input"'), totals["observations"] // 2)
        self.assertEqual(self.page.count('class="signature"'), totals["incidents"])
        fields = sum(
            len(keys)
            for change in self.summary["changes"].values()
            for condition in change["conditions"]
            for keys in condition["mismatches"].values()
        )
        self.assertEqual(self.page.count('<td class="mismatch">'), fields)
        for entry in self.items.values():
            spec = entry.spec
            self.assertIn(escape(spec["scope"]), self.page)
            self.assertIn(f'href="{spec["source"]}"', self.page)
            for side in ("before", "after"):
                self.assertIn(f'href="https://github.com/{spec["repo"]}/commit/{spec[side]}"', self.page)

    def test_preserve_json_types_unicode_and_literal_html(self):
        spec = deepcopy(next(iter(self.items.values())).spec)
        specimen = "</script><img src=x>&"
        spec["title"] = specimen
        spec["cases"] = [
            dict(
                id="trigger",
                kind="incident",
                input={"word": "e\u0301"},
                expected={"ok": True},
                symptom={"ok": 1},
            ),
            dict(id="healthy", kind="control", input={"example": specimen}, expected={"ok": [1]}),
        ]
        rows = [
            dict(
                incident=spec["id"],
                condition=case["id"],
                side=side,
                observed=case["expected"] if side == "after" else {"ok": 1 if i == 0 else [True]},
            )
            for i, case in enumerate(spec["cases"])
            for side in ("before", "after")
        ]
        items = {spec["id"]: Incident(spec, "", "python")}
        page = report.render(items, reversed(rows))
        self.assertNotIn("<img", page)
        self.assertIn(escape(specimen), page)
        self.assertEqual(page.count("Before differs"), 2)
        self.assertEqual(page.count("After matches"), 2)
        self.assertIn(r"e\u0301", page)
        self.assertIn("Show Unicode escapes", page)
        self.assertIn("Original fault reproduced", page)
        rows[0]["observed"] = {"ok": 2}
        self.assertIn("Original fault did not reproduce", report.render(items, rows))

    def test_missing_duplicate_or_unused_observation(self):
        for rows in (
            self.rows[:-1],
            [*self.rows, self.rows[0]],
            [*self.rows, dict(self.rows[0], incident="other")],
        ):
            with self.assertRaises(ValueError):
                report.render(self.items, rows)

    def test_no_external_assets_and_exact_content_hashes(self):
        self.assertNotRegex(self.page, r"\bsrc=|<link\b|\bfetch\(")
        for tag in ("style", "script"):
            (code,) = re.findall(f"<{tag}>(.*?)</{tag}>", self.page, re.S)
            digest = b64encode(sha256(code.encode("utf8")).digest()).decode("ascii")
            self.assertIn(f"{tag}-src 'sha256-{digest}'", self.page)
        self.assertIn("default-src 'none'", self.page)
        self.assertNotIn("innerHTML", self.page)
        self.assertIn('<div id="tools" hidden>', self.page)

    def test_later_revisions_explain_coverage_and_link_each_commit(self):
        plan, adapted, evidence = self.later
        self.assertIn("4/15 checks ran directly", self.page)
        self.assertIn("8/15 ran after dependency updates", self.page)
        self.assertIn("remaining 3 could not run", self.page)
        self.assertEqual(self.page.count('<details class="later">'), len(self.items))
        for name, item in self.items.items():
            part = self.page.split(f'data-change="{name}"', 1)[1].split("</article>", 1)[0]
            repo = item.spec["repo"]
            self.assertIn(f'href="https://github.com/{repo}/commit/{plan["targets"][repo]}"', part)
            if name in plan["unported"]:
                self.assertIn(escape(plan["unported"][name]), part)
                self.assertIn("No comparable output", part)
            elif name in adapted:
                self.assertIn("Ran with updated dependencies", part)
                self.assertIn(escape(adapted[name].spec["scope"]), part)
            else:
                self.assertIn(name, evidence["summary"]["direct"]["completed"])
                self.assertIn("Ran directly", part)

    def test_mem0_reset_distinguishes_the_original_storage_call_from_reopening(self):
        part = self.page.split('data-change="mem0-reset"', 1)[1].split("</aside>", 1)[0]
        self.assertIn("Same output as before the fix", part)
        self.assertIn("owner_after_restart", part)
        self.assertIn("reopened control succeeds", part)
        self.assertIn("https://github.com/mem0ai/mem0/pull/5541", part)
        self.assertIn("/tests/memory/test_storage.py#L284-L301", part)
        self.assertIn("/mem0/memory/main.py#L2155-L2157", part)

    def test_hash_links_use_static_change_ids(self):
        self.assertIn('data-change="nano-memory"', self.page)
        self.assertIn("location.hash.slice(1)", report.JS)
        self.assertIn('window.addEventListener("hashchange", followLink)', report.JS)
        self.assertIn('history.replaceState(null, "", "#" + change.value)', report.JS)

    def test_build_checks_once_before_writing_and_preserves_existing_files(self):
        Path("runs").mkdir(exist_ok=True)
        with TemporaryDirectory(dir="runs") as directory:
            path = Path(directory) / "view" / "index.html"
            with patch.object(study, "check", side_effect=ValueError("changed evidence")) as check:
                with self.assertRaisesRegex(ValueError, "changed evidence"):
                    report.build(path)
                check.assert_called_once_with()
                self.assertFalse(path.exists())
            with patch.object(study, "check", return_value=dict(self.summary, ledger="changed")):
                with self.assertRaisesRegex(ValueError, "ledger changed"):
                    report.build(path)
                self.assertFalse(path.exists())
            with patch.object(snapshot, "check", side_effect=ValueError("snapshot evidence changed")):
                with self.assertRaisesRegex(ValueError, "snapshot evidence changed"):
                    report.build(path)
                self.assertFalse(path.exists())
            with patch.object(study, "check", wraps=study.check) as check:
                report.build(path)
                check.assert_called_once_with()
            self.assertEqual(path.read_bytes(), self.page.encode("utf8"))
            with self.assertRaises(FileExistsError):
                report.build(path)


if __name__ == "__main__":
    unittest.main()
