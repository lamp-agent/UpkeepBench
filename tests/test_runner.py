import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from upkeepbench.run import ask
from upkeepbench.suite import catalogue
from upkeepbench.timeline import DAYS, simulate


class RunnerTests(unittest.TestCase):
    def test_external_protocol(self):
        script = str(Path(__file__).resolve().parents[1] / "examples" / "hold.py")
        with TemporaryDirectory() as root:
            for track in ("paired", "timeline"):
                path = Path(root) / (track + ".jsonl")
                args = [sys.executable, "-B", "-m", "upkeepbench.run", track, str(path),
                        "--solver", sys.executable, "-B", script]
                subprocess.run(args, check=True, capture_output=True, timeout=90)
                log = [json.loads(row) for row in path.read_text(encoding="utf-8").splitlines()]
                if track == "paired":
                    self.assertEqual([r["id"] for r in log], list(catalogue(42)))
                else:
                    self.assertEqual(len(log), len(DAYS))
                    self.assertEqual(simulate(42, log)["passing_windows"], 3)
                self.assertTrue(all(x["patch"] == {} for x in log))
                self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)

    def test_solver_id_cannot_be_dropped(self):
        with self.assertRaises(ValueError):
            ask([sys.executable, "-c", "print('{}')"], {"id": "case"}, 20)
