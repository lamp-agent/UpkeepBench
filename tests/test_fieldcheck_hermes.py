"""Cross-check Hermes' native reads, persisted evidence and cross-process skill updates."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.fieldchecks import hermes
from upkeepbench.fieldchecks.hermes import runner
from upkeepbench.fieldchecks.hermes.__main__ import main
from upkeepbench.lab.guest import parse


class HermesColdTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = parse((hermes.STUDY / "observations.json").read_bytes())

    def test_complete_offline_audit_uses_original_cases(self):
        with patch.object(runner, "acquire", side_effect=AssertionError("no network")):
            result = hermes.check()
            with redirect_stdout(StringIO()):
                self.assertEqual(main(["check"]), 0)
        self.assertEqual(len(result), 8)
        self.assertTrue(result["cron/recurring"]["enabled"])
        self.assertTrue(result["cron/recurring"]["has_error"])
        self.assertFalse(result["cron/once"]["enabled"])
        self.assertTrue(result["cron/interval"]["has_next_run"])
        self.assertEqual(result["backup/removed"]["installed"], "")
        self.assertEqual(result["backup/custom"]["installed"], "Keep my margin notes.")
        self.assertNotIn("notes", result["collision/custom"]["last_manifest"])
        self.assertIn("notes", result["collision/identical"]["last_manifest"])

    def test_original_failure_and_complete_input_coverage_are_required(self):
        for label in ("without_config", "revision", "protocol", "conditions"):
            data = deepcopy(self.raw)
            del data[label]
            with self.subTest(label=label), self.assertRaises(ValueError):
                hermes.verify(data)
        data = deepcopy(self.raw)
        del data["conditions"]["cron/recurring"]
        with self.assertRaises(ValueError):
            hermes.verify(data)

    def test_agreeing_but_wrong_reads_do_not_pass(self):
        for case, field, value in (
            ("recurring", "enabled", 1),  # Strict boolean comparison, including nested records.
            ("recurring", "last_error", "other error"),
            ("once", "state", "scheduled"),
            ("interval", "next_run_at", "2032-06-01T00:00:00+00:00"),
        ):
            data = deepcopy(self.raw)
            row = data["conditions"]["cron/" + case]
            for jobs in (row["disk"]["jobs"], row["reopened"]):
                jobs[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                hermes.verify(data)

    def test_peer_and_cold_read_are_independently_checked(self):
        for update_disk in (False, True):
            data = deepcopy(self.raw)
            row = data["conditions"]["cron/interval"]
            row["reopened"][1]["enabled"] = True
            if update_disk:
                row["disk"]["jobs"][1]["enabled"] = True
            with self.subTest(matching_reads=update_disk), self.assertRaises(ValueError):
                hermes.verify(data)

    def test_skill_report_cannot_hide_missing_customization_or_repeat_updates(self):
        for field in ("backup", "overwrite", "repeat", "claim"):
            data = deepcopy(self.raw)
            notes = data["conditions"]["backup/custom"]
            if field == "backup":
                notes["repeat"]["backup_present"] = True
            if field == "overwrite":
                for phase in ("resolve", "repeat"):
                    notes[phase]["files"]["notes/SKILL.md"] = "Replaced my work."
            if field == "repeat":
                notes["repeat"]["result"]["updated"] = ["notes"]
            if field == "claim":
                collision = data["conditions"]["collision/custom"]
                collision["start"]["files"][".bundled_manifest"] += "notes:0\n"
            with self.subTest(field=field), self.assertRaises(ValueError):
                hermes.verify(data)

    def test_projection_preserves_functions_and_omits_unrelated_cli_imports(self):
        functions = b"def _secure_dir(path):\n    pass\n\ndef _secure_file(path):\n    pass\n"
        output = runner.configuration(b"import an_unrelated_plugin\n" + functions)
        self.assertNotIn(b"an_unrelated_plugin", output)
        self.assertIn(b"def _secure_dir(path):\n    pass", output)
        self.assertIn(b"def _secure_file(path):\n    pass", output)
        with self.assertRaises(ValueError):
            runner.configuration(b"def _secure_file(path):\n    pass\n")

    def test_missing_cache_and_invalid_report_do_not_start_any_worker(self):
        with TemporaryDirectory() as folder, patch.object(runner, "_step") as step:
            invalid = Path(folder) / "empty.json"
            invalid.write_text("{}", encoding="utf8")
            with redirect_stderr(StringIO()):
                self.assertEqual(main(["inspect", str(invalid)]), 2)
                self.assertEqual(main(["rerun", "--cache", folder, "--out", str(invalid)]), 2)
            with self.assertRaises(FileNotFoundError):
                runner.acquire(Path(folder))
            step.assert_not_called()
            self.assertEqual(invalid.read_text(encoding="utf8"), "{}")
