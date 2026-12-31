"""Keep later OpenClaw behavior separate from the old interface failures."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.fieldchecks.openclaw import KEYWORD, SESSIONS, assess, cases, check, rerun, runner
from upkeepbench.fieldchecks.openclaw.__main__ import main
from upkeepbench.incidents import snapshot, study


class ClawFieldCheckTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = check()
        cls.raw = cls.document["record"]

    def test_exact_historical_inputs_and_untouched_prior_failures(self):
        items, plan, ledger, _ = study.load()
        spec, _, original = snapshot.check(items, plan)
        lock = runner.manifest()
        self.assertEqual(lock["revision"], spec["targets"]["openclaw/openclaw"])
        self.assertEqual(len(lock["files"]), 8)
        self.assertEqual(len(cases()), 7)
        for name in (KEYWORD, SESSIONS):
            self.assertIn(name, spec["unported"])
            self.assertNotIn(name, original["adapted"])
            expected = {
                r["condition"]: r["observed"]
                for r in ledger["observations"]
                if r["incident"] == name and r["side"] == "after"
            }
            self.assertEqual(self.document["projections"][name], expected)
            failures = original["direct"][name]["conditions"]
            self.assertEqual(set(failures), set(expected))
            self.assertTrue(all("missing" in v or "incomplete" in v for v in failures.values()))

    def test_unicode_mechanism_and_plain_words(self):
        rows = self.raw["observations"][KEYWORD]
        self.assertEqual(rows["mixed-forms"]["body"]["rows"], [1, 2, 3, 4])
        self.assertEqual(rows["mixed-forms"]["without_variants"]["rows"], [1])
        self.assertEqual(rows["plain-words"]["body"], rows["plain-words"]["without_variants"])
        self.assertEqual(rows["plain-words"]["body"]["rows"], [5])

    def test_watch_suppresses_sync_despite_edits_and_deletions_need_no_rebuild(self):
        rows = self.raw["observations"][SESSIONS]
        self.assertEqual(rows["watch"]["scan"], rows["edited"]["scan"])
        self.assertFalse(rows["watch"]["admitted"])
        self.assertTrue(rows["edited"]["admitted"])
        self.assertTrue(rows["deleted"]["reconcile"])
        self.assertEqual(rows["deleted"]["scan"]["dirtyFiles"], [])
        self.assertTrue(rows["deleted"]["admitted"])
        self.assertFalse(rows["deleted"]["plan"]["indexAll"])

    def test_changed_observations_are_detected_even_if_projected_fields_are_unchanged(self):
        for name, key, field, change in (
            (KEYWORD, "mixed-forms", "body", {"match": '"Andre"'}),
            (KEYWORD, "plain-words", "without_variants", {"intact": False}),
            (SESSIONS, "unchanged", "plan", {"indexAll": True}),
            (SESSIONS, "deleted", "scan", {"hasStaleIndexedPaths": False}),
            (SESSIONS, "edited", "scan", {"dirtyFiles": []}),
        ):
            with self.subTest(incident=name, case=key):
                record = deepcopy(self.raw)
                record["observations"][name][key][field].update(change)
                with self.assertRaises(ValueError):
                    assess(record)
        altered = deepcopy(self.raw)
        altered["observations"][SESSIONS]["watch"]["plan"]["existingRows"][0]["size"] = 81
        with self.assertRaises(ValueError):
            assess(altered)

    def test_unlisted_missing_and_duplicated_cases(self):
        for action in ("missing", "extra", "copy"):
            with self.subTest(action=action):
                record = deepcopy(self.raw)
                data = record["observations"][SESSIONS]
                if action == "missing":
                    del data["watch"]
                elif action == "extra":
                    data["extension"] = data["watch"]
                else:
                    data["watch"] = data["edited"]
                with self.assertRaises(ValueError):
                    assess(record)

    def test_source_and_probe_are_checked_before_any_guest_code_runs(self):
        with patch.object(runner, "_probe", return_value="different probe"):
            with self.assertRaises(ValueError):
                check()
        with patch.object(runner.sources, "cached", return_value=b"other files"):
            with self.assertRaisesRegex(ValueError, "unexpected OpenClaw bytes"):
                runner.acquire()

    def test_offline_check_and_replay_contract(self):
        output = StringIO()
        with patch.object(runner, "capture") as capture, redirect_stdout(output):
            self.assertEqual(main(["check"]), 0)
            capture.assert_not_called()
            capture.return_value = deepcopy(self.raw)
            capture.return_value["runtime"]["node"] = "26.0.0"
            self.assertEqual(rerun(reverse=True)["record"]["runtime"]["node"], "26.0.0")
            self.assertTrue(capture.call_args.kwargs["reverse"])
        self.assertIn("5 controls", output.getvalue())
        with (
            patch.object(runner, "capture", side_effect=FileNotFoundError()),
            redirect_stderr(StringIO()),
        ):
            self.assertEqual(main(["rerun", "--cache", str(Path("runs") / "empty")]), 2)
