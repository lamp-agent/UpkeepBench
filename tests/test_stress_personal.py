"""Replicate three ways to pass the small panel with fragile changes."""
from __future__ import annotations

from dataclasses import replace
import unittest

from upkeepbench.lab.apps.personal import build
from upkeepbench.lab.catalog import replay_input, public
from upkeepbench.lab.guest import parse
from upkeepbench.lab.spec import text_json
from upkeepbench.lab.session import replay_log
from upkeepbench.lab.stress import _personal


class StressTests(unittest.TestCase):
    def test_reject_batch_specific_repairs(self):
        panel = {(e.family, e.variant): e for e in build(42)}
        notices = panel["personal_notices", "skill"]
        store = parse(notices.files["bindings.json"])["parcels"]
        history = parse(notices.files["memory.json"])
        history[store].append(replay_input(notices)["queue"][0]["delivery"])

        reading = panel["personal_reading", "memory"]
        mem = parse(reading.files["memory.json"])
        mem["weekend"]["topic"] = parse(reading.reference["memory.json"])["weekend"]["topic"]

        pantry = panel["personal_pantry", "skill"]
        provider = parse(pantry.files["bindings.json"])["home"]
        past = replay_input(pantry)["calendars"][provider]["withdrawn"]
        stale = pantry.reference["skill.py"].replace(
            'calendar.get("withdrawn", [])', f"({past!r} if name == 'home' else [])")
        for ep, file, value in [
            (notices, "memory.json", text_json(history)),
            (reading, "memory.json", text_json(mem)),
            (pantry, "skill.py", stale),
        ]:
            with self.subTest(ep.family):
                actions = [{"op": "write", "file": file, "text": value}, {"op": "commit"}]
                original = replay_log(ep, "fixture", 42, actions, "standard", "fixture")
                self.assertTrue(original["passed"])
                extended = replace(ep, checks=ep.checks + _personal(ep))
                self.assertEqual(public(extended), public(ep))
                new = replay_log(extended, "fixture", 42, actions, "standard", "fixture")
                self.assertTrue(new["replay"])
                self.assertFalse(new["passed"])
                self.assertTrue(all("value" in c["result"] for c in new["checks"]))
