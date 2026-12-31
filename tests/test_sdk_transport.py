"""The child sees only the current packet, and a broken transport never publishes a run."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from upkeepbench.sdk import AgentError, Benchmark, main

ONE = {"panel": "mail-digest", "cues": ["ordinary"], "histories": ["exception"]}
HOLD = """import sys
for line in sys.stdin.buffer:
    print('{"action":"hold"}', flush=True)
"""


class StdioProtocol(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name, "child with spaces.py")
        self.output = self.file.with_suffix(".json")
        self.bench = Benchmark()

    def script(self, text):
        self.file.write_text(text, encoding="utf8")
        return self.file

    def fail_child(self, script, message, timeout=5):
        with self.assertRaisesRegex(AgentError, message):
            self.bench.run(client=self.script(script), out=self.output, timeout=timeout, **ONE)
        self.assertFalse(self.output.exists())

    def test_one_persistent_client_with_stderr_separated_and_no_shell_expansion(self):
        literal = "my file & $HOME %TEMP% ; *"
        self.script(f"""import json, sys
assert sys.argv[1] == {literal!r}
sys.stderr.write('ignored' * 100000)
for count, line in enumerate(sys.stdin.buffer, 1):
    packet = json.loads(line.decode('utf8'))
    assert set(packet) == {{'order', 'lookups', 'remaining', 'costs'}}
    assert not (set(packet['order']) & {{'target', 'case', 'goal'}})
    print(json.dumps({{'action': str(count)}}), flush=True)
""")
        doc = self.bench.run(
            command=[sys.executable, "-IBu", self.file, literal],
            panel="mail-digest",
            cues=["ordinary"],
            histories=["exception", "return"],
        )
        actions = [
            call["action"]["action"]
            for row in doc["episodes"]
            for step in row["steps"]
            for call in step["calls"]
        ]
        self.assertEqual(actions, ["1", "2", "3", "4"])
        self.assertEqual(self.bench.inspect(doc), doc)

    def test_frame_errors(self):
        for data, message in (
            (b"[]\n", "JSON object"),
            (b'{"a":0,"a":1}\n', "unique keys"),
            (b'{"n":1e999}\n', "JSON object"),
            (b'{"x":"\xff"}\n', "UTF-8"),
            (b"{}", "without a newline"),
            (b" " * 65540 + b"\n", "exceeds"),
        ):
            with self.subTest(message=message):
                script = (
                    "import sys\nsys.stdin.buffer.readline()\nsys.stdout.buffer.write("
                    + repr(data)
                    + ")"
                )
                self.fail_child(script, message)

    def test_timeout_early_exit_late_exit_and_extra_output(self):
        self.fail_child("import time\ntime.sleep(15)", "timed out waiting for reply 1", timeout=0.4)
        self.fail_child("raise SystemExit(7)", "stopped before completing reply 1")
        self.fail_child(HOLD + "raise SystemExit(7)", "exited with code 7")
        self.fail_child(HOLD + "print('{}')", "extra output")
        self.fail_child(HOLD + "import time\ntime.sleep(15)", "timed out", timeout=0.7)

    def test_invalid_args_are_rejected_before_spawn(self):
        self.script("raise SystemExit(88)")
        for command in ("echo something", [], [sys.executable, None], ["invalid\0argv"]):
            with self.assertRaises(ValueError):
                self.bench.run(command=command, **ONE)
        for timeout in (0, -1, 3601, True, float("nan"), float("inf"), 10**400):
            with self.assertRaises(ValueError):
                self.bench.run(client=self.file, timeout=timeout, **ONE)
        with self.assertRaisesRegex(AgentError, "executable not found"):
            self.bench.run(command=[self.file.with_suffix(".missing")], **ONE)
        with self.assertRaises(ValueError):
            self.bench.run(client=self.file, panel="missing")

    @unittest.skipUnless(os.name == "nt", "Windows command scripts can invoke cmd.exe implicitly")
    def test_windows_batch_files_are_rejected(self):
        batch = self.file.with_suffix(".cmd")
        batch.write_text("@exit /b 1", encoding="ascii")
        with self.assertRaisesRegex(AgentError, "Windows command script"):
            self.bench.run(command=[batch], **ONE)

    def test_cli_returns_nonzero_and_omits_agent_logs(self):
        self.script("import sys\nsys.stderr.write('CHILD LOG')\nraise SystemExit(3)")
        errors = io.StringIO()
        with redirect_stderr(errors):
            code = main(["run", "--client", str(self.file), "--out", str(self.output)])
        self.assertEqual(code, 2)
        self.assertIn("before completing reply 1", errors.getvalue())
        self.assertNotIn("CHILD LOG", errors.getvalue())
        self.assertFalse(self.output.exists())
