"""Interruption and exact replay of the invoice collector using archived decisions."""

from __future__ import annotations

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from scripts import record_invoices as record
from upkeepbench.lab.guest import parse

ROOT = Path(__file__).resolve().parents[1] / "studies/native-v0.15"
V = {
    "invoices": {"printer": "Quinn"},
    "steps": [],
    "remaining": 5,
    "conversation": ["Example"],
}


class Replies:
    """Read original turns in execution order, independent of JSON key order."""

    def __init__(self, name, fail=None):
        self.doc = parse((ROOT / name / "nanobot.json").read_bytes())
        self.who = self.doc["provider"]
        self.calls = []
        for opening in ("once", "lasting"):
            keys = [opening] + [
                f"{opening}/{b}/{s}"
                for b in ("kept", "sync")
                for s in ("resume", "fresh")
            ]
            for key in keys:
                self.calls.extend(self.doc["turns"][key]["calls"])
        self.fail = fail
        self.sent = 0

    def identity(self):
        return self.who

    def __call__(self, view):
        if self.sent == self.fail:
            self.fail = None
            raise OSError("transport stopped")
        value = self.calls[self.sent]
        self.sent += 1
        return value["record"]


class PrefixTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.work = self.root / "replies"
        self.out = self.root / "result.json"

    def collect(self, provider):
        def execute(turn):
            while turn.respond() is not None:
                pass

        with (
            patch.object(record.providers, "Local", return_value=provider),
            patch.object(record, "Native") as native,
        ):
            engine = native.return_value.__enter__.return_value
            engine.runtime = provider.doc["runtime"]
            engine.side_effect = execute
            return record.collect(
                checkout=None,
                python=None,
                tokenizer=None,
                weights=None,
                port=0,
                work=self.work,
                device="cpu",
                out=self.out,
            )

    def test_unchanged_trace_despite_interruption_including_truncated_calls(self):
        provider = Replies("granite", fail=8)
        with self.assertRaisesRegex(OSError, "transport"):
            self.collect(provider)
        self.assertFalse(self.out.exists())
        self.assertEqual(provider.sent, 8)
        result = self.collect(provider)
        self.assertEqual(provider.sent, len(provider.calls))
        self.assertEqual(parse(self.out.read_bytes()), provider.doc)
        self.assertEqual(record.study.inspect(result), provider.doc["counts"])
        with self.assertRaises(FileExistsError):
            self.collect(provider)

    def test_complete_prefix_restores_workspaces_without_more_inference(self):
        provider = Replies("qwen")
        document = self.collect(provider)
        self.out = self.root / "replayed.json"
        self.assertEqual(self.collect(provider), document)
        self.assertEqual(document, provider.doc)
        self.assertEqual(provider.sent, len(provider.calls))

    def test_each_occurrence_gets_a_distinct_record_and_device_must_match(self):
        provider = Replies("granite")
        journal = record.Journal(self.work, provider, "cpu")
        journal(V)
        journal(V)
        journal.verify()
        self.assertEqual(provider.sent, 2)
        with self.assertRaisesRegex(ValueError, "device"):
            record.Journal(self.work, provider, "cuda")
        with self.assertRaisesRegex(ValueError, "model"):
            record.Journal(self.work, Replies("qwen"), "cpu")
        resumed = record.Journal(self.work, provider, "cpu")
        with self.assertRaisesRegex(ValueError, "request changed"):
            resumed(dict(V, remaining=3))
        self.assertEqual(provider.sent, 2)
        resumed(V)
        with self.assertRaisesRegex(ValueError, "trailing"):
            resumed.verify()

    def test_refuses_gaps_and_edits_before_requesting_more_tokens(self):
        provider = Replies("granite", fail=4)
        with self.assertRaises(OSError):
            self.collect(provider)
        path = self.work / "000001.json"
        data = path.read_bytes()
        path.unlink()
        with self.assertRaisesRegex(ValueError, "continuous prefix"):
            self.collect(provider)
        doc = parse(data)
        doc["record"]["finish"] = "edited"
        record.save(path, doc)
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.collect(provider)
        self.assertEqual(provider.sent, 4)

    def test_missing_final_record_is_not_a_shorter_replay(self):
        provider = Replies("qwen")
        log = record.Journal(self.work, provider, "cpu")
        log(V)
        log(V)
        (self.work / "000001.json").unlink()
        with self.assertRaisesRegex(ValueError, "progress"):
            record.Journal(self.work, provider, "cpu")
        self.assertEqual(provider.sent, 2)

    def test_concurrent_or_stale_writer_stops_before_inference(self):
        provider = Replies("qwen")
        current = record.Journal(self.work, provider, "cpu")
        stale = record.Journal(self.work, provider, "cpu")
        with current._writer(), self.assertRaisesRegex(ValueError, "writer"):
            stale(V)
        self.assertEqual(provider.sent, 0)
        current(V)
        with self.assertRaisesRegex(ValueError, "writer"):
            stale(V)
        self.assertEqual(provider.sent, 1)

    def test_final_report_must_match_exactly_even_when_actions_are_unchanged(self):
        provider = Replies("qwen")
        doc = deepcopy(self.collect(provider))
        item = doc["turns"]["once"]["calls"][0]["record"]
        item["content"] += " "
        item["usage"]["prompt_tokens"] += 1
        doc["counts"]["prompt_tokens"] += 1
        record.study.inspect(doc)
        ledger = record.Journal(self.work, provider, "cpu")
        ledger.index = len(ledger.rows)
        with self.assertRaisesRegex(ValueError, "differ from the journal"):
            ledger.verify(doc)

    def test_final_recheck_and_output_separation(self):
        provider = Replies("qwen")
        journal = record.Journal(self.work, provider, "cpu")
        journal(V)
        (self.work / "000000.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "damaged"):
            journal.verify()
        self.out = self.work / "end.json"
        with self.assertRaisesRegex(ValueError, "outside"):
            self.collect(provider)
        self.assertEqual(provider.sent, 1)
