"""Exercise the Relay external adapter without Docker, model calls or skill execution."""

from copy import deepcopy
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock, patch

from examples.relay_client import answer
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.relay import client, protocol, runtime


def fake_worker(labels, lock, files, jobs, cache):
    return [{"value": "placeholder"} for _ in jobs]


class RelayClientTests(TestCase):
    def setUp(self):
        mock = patch.object(runtime, "run_pinned", side_effect=fake_worker)
        self.worker = mock.start()
        self.addCleanup(mock.stop)

    def test_only_public_packets_cross_wire_and_offline_replay_uses_no_workers(self):
        reader, writer = Mock(), Mock()
        packets = []

        def respond(limit):
            self.assertEqual(limit, client.LIMIT + 1)
            self.assertEqual(writer.flush.call_count, len(packets) + 1)
            self.assertEqual(writer.write.call_count, len(packets) + 1)
            (raw,) = writer.write.call_args.args
            packet = parse(raw)
            self.assertEqual(
                set(packet),
                {"model", "seed", "temperature", "stream", "max_tokens", "response_format", "messages"},
            )
            self.assertEqual([m["role"] for m in packet["messages"]], ["system", "user"])
            self.assertTrue(raw.endswith(b"\n"))
            packets.append(hash_value(packet))
            return canonical(answer(packet)).encode("ascii") + b"\r\n"

        reader.readline.side_effect = respond
        archive = client.interact(reader, writer)
        self.assertEqual([r["request"] for r in archive["rows"]], packets)
        self.assertEqual(archive["calls"], len(set(packets)))
        self.assertIsNone(archive["usage"])
        self.assertTrue(all(r["record"]["usage"] is None for r in archive["rows"]))
        self.worker.reset_mock()
        result = client.verify(parse(canonical(archive)))
        self.worker.assert_not_called()
        self.assertIsNone(result["usage"])
        self.assertEqual(result["calls"], 36)
        self.assertEqual(result["summary"]["own"]["owner_settings_errors"], 0)
        self.assertGreater(result["summary"]["erased"]["owner_settings_errors"], 0)
        self.assertEqual(result["summary"]["own"]["strict"], 0)
        self.assertEqual(result, client.rerun(archive))
        self.assertEqual(self.worker.call_count, len(archive["ledger"]))

    def test_metered_calls_and_atomic_rejection(self):
        def respond(packet):
            packet.clear()  # Mutating an observation must not affect playback.
            return {
                "content": "invalid",
                "finish": "length",
                "usage": {"prompt_tokens": 17, "completion_tokens": 30, "elapsed_ms": 9},
            }

        archive = client.collect(respond)
        result = client.verify(archive)
        n = result["calls"]
        self.assertLess(n, 36)  # Identical decisions after an empty handoff are shared.
        self.assertEqual(
            result["usage"],
            {"calls": n, "prompt_tokens": 17 * n, "completion_tokens": 30 * n, "elapsed_ms": 9 * n},
        )
        self.assertEqual(result["summary"]["own"]["invalid_actions"], 24)

    def test_replay_rejects_incomplete_or_changed_evidence(self):
        original = client.collect(answer)
        self.worker.reset_mock()
        for field in ("digest", "version", "order", "extra", "lost", "ledger", "usage"):
            changed = deepcopy(original)
            if field == "version":
                changed["version"] = "other"
            elif field == "order":
                changed["rows"].reverse()
            elif field == "extra":
                changed["rows"].append(original["rows"][0])
            elif field == "lost":
                changed["rows"].pop()
            elif field == "ledger":
                changed["ledger"][0]["outputs"][0]["value"] = "edited"
            elif field == "usage":
                changed["usage"] = {}
            if field == "digest":
                changed["digest"] = "stale"
            else:
                del changed["digest"]
                changed["digest"] = hash_value(changed)
            with self.subTest(field=field), self.assertRaises(ValueError):
                client.rerun(changed)
        self.worker.assert_not_called()

    def test_rerun_detects_fresh_docker_mismatch(self):
        archive = client.collect(answer)
        self.worker.side_effect = lambda *args: [{"value": "other"} for _ in args[3]]
        with self.assertRaisesRegex(ValueError, "request"):
            client.rerun(archive)

    def test_transport_rejects_corruption_and_inconsistent_telemetry(self):
        for raw in (
            b"",
            b"{}",
            b"\xff\n",
            b"{}\r \n",
            b" " * client.LIMIT + b"\n",
            b"{}\n",
            b'{"usage":null,"usage":null}\n',
        ):
            with self.subTest(raw=raw[:10]), self.assertRaises(ValueError):
                client.interact(BytesIO(raw), BytesIO())
        for n in (True, -1, protocol.TOKENS + 1, 4):
            counted = {
                "content": "{}",
                "finish": "stop",
                "usage": {"prompt_tokens": 12, "completion_tokens": n, "elapsed_ms": 1},
            }
            calls = iter([counted, {"content": "{}", "finish": "stop", "usage": None}])
            with self.subTest(tokens=n), self.assertRaises(ValueError):
                client.collect(lambda _, responses=calls: next(responses))
