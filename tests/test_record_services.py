"""Interrupt real request sequences and check exact recovery without a model."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import record_services as record
from upkeepbench.lab.guest import parse

STUDIES = Path(__file__).resolve().parents[1] / "studies"


class ServiceCollectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.work = root / "log"
        self.out = root / "result.json"
        self.weights = root / "fixture.gguf"
        self.weights.write_bytes(b"local fixture")

    def collect(self, arm, device="cpu", **kwargs):
        return record.collect(
            arm=arm,
            port=8118,
            device=device,
            weights=self.weights,
            work=self.work,
            out=self.out,
            **kwargs,
        )

    def replay(self, arm, pilot, source):
        raw = (STUDIES / source).read_bytes()
        doc = parse(raw)
        identity, calls = doc["identity"], doc["records"]
        received = []
        stops = [5]

        def provider(port, body):
            if stops and len(received) == stops[0]:
                stops.pop()
                raise ConnectionError("offline")
            self.assertEqual(port, 8118)
            expected = calls[len(received)]
            self.assertEqual(record.hash_value(body), expected["request"])
            received.append(body)
            return expected["reply"]

        with (
            patch.object(record, "check_server", return_value=identity["server"]),
            patch.object(record, "digest", return_value=identity["weights_sha256"]),
            patch.object(pilot, "_call", side_effect=provider),
        ):
            device = identity["device"]
            with self.assertRaisesRegex(ConnectionError, "offline"):
                self.collect(arm, device)
            self.assertFalse(self.out.exists())
            with self.assertRaisesRegex(ValueError, "changed"):
                self.collect("reverse", device)
            self.assertEqual(len(received), 5)
            self.assertEqual(self.collect(arm, device), doc)
            self.assertEqual(self.out.read_bytes(), raw)
            self.assertEqual(len(received), len(calls))
            with self.assertRaises(FileExistsError):
                self.collect(arm, device)

    def test_order_panel(self):
        self.replay("repeat", record.orders, "autonomy-v0.16/qwen/repeat.json")

    def test_weekly_panel(self):
        self.replay("weekly", record.weekly, "joint-v0.20/qwen.json")

    def test_reject_invalid_launch_before_contacting_server(self):
        with patch.object(record, "check_server") as server:
            with self.assertRaises(ValueError):
                self.collect("weekly", "metal")
            with self.assertRaises(ValueError):
                self.collect("unknown")
            self.out = self.work / "result.json"
            with self.assertRaises(ValueError):
                self.collect("all")
            server.assert_not_called()
        self.assertFalse(self.work.exists())

    def test_changed_server_before_first_call(self):
        with (
            patch.object(record, "check_server", side_effect=["build-a", "build-b"]),
            patch.object(record.orders, "_call") as provider,
        ):
            with self.assertRaisesRegex(ValueError, "different model server"):
                self.collect("rotate")
            provider.assert_not_called()
        self.assertFalse(self.out.exists())
        self.assertFalse((self.work / "000000.json").exists())


if __name__ == "__main__":
    unittest.main()
