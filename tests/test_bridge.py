"""Offline Watch bridge tests using public fixtures and a synthetic service."""
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from upkeepbench import bridge
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.watch.catalog import cases
from upkeepbench.watch.protocol import manifest
from upkeepbench.watch.score import score


def record(content='{"actions":[],"note":""}', finish="stop", **usage):
    counts = dict(prompt_tokens=20, completion_tokens=3, elapsed_ms=5)
    return dict(content=content, finish=finish, usage={**counts, **usage})


def line(value):
    return canonical(value).encode() + b"\n"


class BridgeTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = {s.name: s.active[0].expected for _, s in cases()}

    def service(self, family, upgraded, files, requests):
        result = {"error": "skill failed"} if upgraded else {"value": self.examples[family]}
        return [result] * len(requests)

    def test_exact_flushed_public_requests_raw_failures_and_score_replay(self):
        replies = [record("{"), record(None, "length"), record('{"actions":[],"actions":[]}'),
                   record('{"actions":[],"note":"保留"}', completion_tokens=1024)]
        replies.extend(record() for _ in range(112 - len(replies)))
        wire = BytesIO()
        writer = Mock(wraps=wire)
        reader = Mock()

        def reply(limit):
            count = reader.readline.call_count
            self.assertEqual((writer.write.call_count, writer.flush.call_count), (count, count))
            self.assertEqual(limit, bridge.MAX_LINE + 1)
            return line(replies[count - 1])

        reader.readline.side_effect = reply
        archive = bridge.run(reader, writer, self.service, "local-demo")
        expected = dict(panel=hash_value(manifest()), label="local-demo",
                        transport="stdio-jsonl-v1", self_reported=["label", "usage"])
        self.assertEqual(archive["identity"], expected)
        events = [e for log in archive["logs"].values() for e in log]
        self.assertEqual([e["record"] for e in events], replies)
        self.assertEqual([e["error"] for e in events[:3]],
                         ["invalid JSON", "incomplete generation", "invalid JSON"])
        requests = wire.getvalue().splitlines(keepends=True)
        for raw, event in zip(requests, events, strict=True):
            payload = parse(raw)
            self.assertEqual(raw, line(payload))
            self.assertEqual(hash_value(payload), event["request"])
        # Replay regenerates the public body for every hash, rejecting wrappers or hidden fields.
        result = score({"candidate": archive}, self.service, controls=(), workers=1)
        self.assertEqual(result["totals"]["candidate"]["invalid"], 3)

    def test_reject_bad_framing_or_protocol_without_reading_another_reply(self):
        valid = line(record())
        invalid = [
            b"", b" \r\n", valid[:-1], b"\xff\n", b"{} {}\n", b"null\n",
            valid.replace(b'"finish":', b'"finish":"stop","finish":'),
            valid.replace(b'"elapsed_ms":', b'"elapsed_ms":1,"elapsed_ms":'),
            valid.replace(b'"elapsed_ms":5', b'"elapsed_ms":NaN'),
            valid.replace(b'"elapsed_ms":5', b'"extra":1e999,"elapsed_ms":5'),
            line(record(completion_tokens=1025)), line(record(completion_tokens=True)),
            line(record(prompt_tokens=-1)), line(record(elapsed_ms=1.5)),
            line(dict(record(), usage={})), line(dict(record(), extra=False)),
            line(record(content={})), line(record(finish=None)),
        ]
        for i, raw in enumerate(invalid):
            reader = Mock()
            reader.readline.side_effect = [raw, valid]
            with self.subTest(i=i), self.assertRaises(ValueError):
                bridge.run(reader, BytesIO(), self.service, "test")
            reader.readline.assert_called_once()
        huge = BytesIO(b" " * (bridge.MAX_LINE * 2) + valid)
        with self.assertRaisesRegex(ValueError, "exceeds"):
            bridge.run(huge, BytesIO(), self.service, "test")
        self.assertEqual(huge.tell(), bridge.MAX_LINE + 1)

    def cli(self, out, data, *args):
        stdout, stderr = BytesIO(), StringIO()
        streams = SimpleNamespace(stdin=SimpleNamespace(buffer=BytesIO(data)),
                                  stdout=SimpleNamespace(buffer=stdout), stderr=stderr)
        with patch.object(bridge, "sys", streams), patch.object(bridge, "Runtime") as runtime:
            runtime.return_value = self.service
            status = bridge.main(["--out", str(out), "--label", "local-demo", *args])
        return status, stdout.getvalue(), stderr.getvalue(), runtime

    def test_cli_accepts_utf8_crlf_and_never_overwrites(self):
        raw = json.dumps(record("中文"), ensure_ascii=False).encode() + b"\r\n"
        with TemporaryDirectory() as directory:
            out = Path(directory) / "new" / "answers.json"
            code, prompts, message, runtime = self.cli(out, raw * 112, "--cache", directory)
            self.assertEqual(code, 0, message)
            runtime.assert_called_once_with(Path(directory))
            self.assertEqual(len(prompts.splitlines()), 112)
            saved = out.read_bytes()
            self.assertEqual(parse(saved)["logs"]["sheets"][0]["record"]["content"], "中文")
            code, prompts, message, runtime = self.cli(out, b"")
            self.assertNotEqual(code, 0)
            self.assertEqual(prompts, b"")
            self.assertIn("exists", message)
            runtime.assert_not_called()
            self.assertEqual(out.read_bytes(), saved)

    def test_cli_incomplete_or_malformed_exchange_never_publishes(self):
        with TemporaryDirectory() as directory:
            out = Path(directory) / "answers.json"
            for broken in (b"", b"bad\n", line(record(completion_tokens=1025))):
                code, prompts, message, runtime = self.cli(out, line(record()) + broken)
                self.assertNotEqual(code, 0)
                self.assertTrue(message)
                self.assertEqual(len(prompts.splitlines()), 2)
                self.assertFalse(out.exists())
                runtime.assert_called_once_with(Path("runs/wheels"))

    def test_runtime_failure_and_late_output_collision(self):
        with TemporaryDirectory() as directory:
            out = Path(directory) / "answers.json"
            with patch.object(self, "service", side_effect=RuntimeError("worker unavailable")):
                code, prompts, message, _ = self.cli(out, b"")
            self.assertNotEqual(code, 0)
            self.assertEqual(prompts, b"")
            self.assertIn("worker unavailable", message)
            self.assertFalse(out.exists())

            def concurrent_save(*args):
                out.write_bytes(b"another run")
                return {}

            with patch.object(bridge, "run", side_effect=concurrent_save):
                code, _, _, _ = self.cli(out, b"")
            self.assertNotEqual(code, 0)
            self.assertEqual(out.read_bytes(), b"another run")
