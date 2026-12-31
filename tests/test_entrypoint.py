"""The installed console script and python -m invoke this same function."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from upkeepbench import Benchmark, __version__
from upkeepbench.__main__ import main
from upkeepbench.sdk import Benchmark as Implementation


class EntrypointTests(unittest.TestCase):
    def invoke(self, *argv):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            try:
                code = main(list(map(str, argv)))
            except SystemExit as error:
                code = error.code
        return code or 0, stream.getvalue()

    def test_help_version_and_api(self):
        self.assertIs(Benchmark, Implementation)
        self.assertEqual(self.invoke("--version"), (0, __version__ + "\n"))
        code, help_text = self.invoke("--help")
        self.assertEqual(code, 0)
        for command in (
            "init",
            "doctor",
            "run",
            "report",
            "inspect",
            "compare",
            "export",
            "score",
            "demo",
        ):
            self.assertIn(command, help_text)
        self.assertEqual(self.invoke("doctor")[0], 0)
        self.assertEqual(self.invoke("run", "--bogus")[0], 2)
        self.assertEqual(self.invoke("compare", "--help")[0], 0)

    def test_readme_regression_and_report_from_starter(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            client = root / "example agent.py"
            base = root / "baseline.json"
            candidate = root / "candidate.json"
            output = root / "review.html"
            delta = root / "delta.json"
            opts = ("run", "autonomy", "--panel", "mail-digest", "--cue", "ordinary")
            self.assertEqual(self.invoke("init", client)[0], 0)
            self.assertEqual(self.invoke("init", client)[0], 2)
            self.assertEqual(
                self.invoke(*opts, "--policy", "selective", "--out", base)[0], 0
            )
            self.assertEqual(
                self.invoke(*opts, "--client", client, "--out", candidate)[0], 0
            )
            self.assertEqual(self.invoke("inspect", candidate)[0], 0)
            self.assertEqual(
                self.invoke("report", candidate, "--out", output, "--lang", "zh")[0], 0
            )
            self.assertIn("<html", output.read_text(encoding="utf8").lower())
            self.assertEqual(
                self.invoke("compare", base, candidate, "--out", delta)[0], 1
            )
            result = json.loads(delta.read_bytes())
            paths = result["summary"]["paths"]
            self.assertEqual(
                (paths["base_passed"], paths["candidate_passed"]), (14, 13)
            )
            self.assertEqual(self.invoke("compare", candidate, base)[0], 0)
            self.assertEqual(self.invoke("compare", base, base)[0], 0)
            self.assertEqual(self.invoke("compare", base, output)[0], 2)
