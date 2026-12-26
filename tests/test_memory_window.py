"""Post-study capacity diagnostic, independent of the full model panel."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.memory import __main__ as cli
from upkeepbench.memory import protocol, reference, storage, study, window


class MemoryWindowTests(TestCase):
    def test_four_receipts_isolate_two_independent_instructions(self):
        with (
            patch.object(storage.sources, "materialize") as source,
            patch.object(storage.runtime, "run") as worker,
        ):
            rows, store = window.review()
            self.assertGreater(store.complete(), 0)
            self.assertEqual(len(rows), 8)
            for row in rows:
                limited = row["revision"] == "before" and row["capacity"] in (2, 3)
                shortest = limited and row["capacity"] == 2
                expected = [5, 6] if shortest else [4, 5, 6] if limited else [3, 4, 5, 6]
                self.assertEqual(row["pending"], expected)
                self.assertEqual(row["primary"]["upper"], 2 if limited else 4)
                self.assertEqual(row["peer"]["upper"], 2 if shortest else 4)
                self.assertEqual(row["primary"]["groups"], 1 if shortest else 2 if limited else 4)
                self.assertEqual(row["return_passed"], 1 if shortest else 2 if limited else 4)
            self.assertEqual(window.evaluate(store), rows)
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(cli.main(["window"]), 0)
            self.assertIn("4,5,6", output.getvalue())
            source.assert_not_called()
            worker.assert_not_called()

    def test_public_table_is_bound_to_observations(self):
        with TemporaryDirectory() as folder:
            document = protocol.parse(window.ROOT.read_bytes())
            document["rows"][0]["return_passed"] = 4
            path = Path(folder) / "copy.json"
            study.save(path, document)
            with self.assertRaisesRegex(ValueError, "changed"):
                window.review(path)
            with self.assertRaisesRegex(ValueError, "native collection"):
                window.record(reference.Simulator(), path)

    def test_fresh_check_requires_native_execution(self):
        with (
            patch.object(storage.Store, "rerun", side_effect=ValueError("changed storage")) as rerun,
            redirect_stdout(StringIO()) as out,
            patch.object(cli.sys, "stderr", StringIO()),
        ):
            self.assertEqual(cli.main(["window", "--fresh", "--workers", "2"]), 2)
        self.assertEqual(rerun.call_args.args[1], 2)
        self.assertEqual(out.getvalue(), "")
