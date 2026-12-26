"""Offline guardrails independent of the measured pilot files."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.memory import __main__ as cli
from upkeepbench.memory import evidence, storage, study


class MemoryCLITests(TestCase):
    def test_invalid_request_fails_before_source_or_server_access(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(storage.sources, "materialize") as fetch,
            patch.object(cli.runner, "check_server") as start,
        ):
            root = Path(folder)
            client = root / "trusted.py"
            client.write_text("", encoding="utf8")
            out = root / "result.json"
            for args, message in (
                (["--client", str(client), "--workers", "2"], "workers 1"),
                (["--weights", str(client)], "port"),
                (["--client", str(root)], "expected a file"),
                (["--client", str(client), "--port", "8232"], "weights"),
                (["--client", str(client), "--work", str(root)], "resumable"),
                (["--weights", str(root), "--port", "8232"], "expected a file"),
                (["--weights", str(client), "--port", "0"], "port"),
            ):
                with self.subTest(args=args), redirect_stderr(StringIO()) as err:
                    self.assertEqual(cli.main(["run", *args, "--out", str(out)]), 2)
                    self.assertIn(message, err.getvalue())
            self.assertFalse(out.exists())
            fetch.assert_not_called()
            start.assert_not_called()

    def test_cli_explains_damaged_case_input(self):
        with (
            patch.object(cli.protocol, "cases", side_effect=KeyError("service")),
            redirect_stdout(StringIO()) as out,
            redirect_stderr(StringIO()) as err,
        ):
            self.assertEqual(cli.main(["check"]), 2)
        self.assertIn("structure", err.getvalue())
        self.assertEqual("", out.getvalue())

    def test_unavailable_offline_archive_never_enters_collection(self):
        with patch.object(storage.sources, "materialize") as source:
            for malformed in (None, [], 3, {}, {"blobs": [], "transitions": []}):
                with self.subTest(value=malformed), self.assertRaises(ValueError):
                    study._archived(malformed)
            source.assert_not_called()

    def test_ceiling_for_fixed_inputs_keeps_repeated_samples(self):
        result = evidence.grouped([("a", 1, 1), ("a", 2, 2), ("b", 1, 1), ("a", 1, 1)])
        self.assertEqual(
            result,
            {
                "decisions": 4,
                "groups": 2,
                "conflicting_groups": 1,
                "upper": 3,
                "observed": 4,
                "different_outputs": 1,
            },
        )
        with self.assertRaises(ValueError):
            evidence.grouped([])
