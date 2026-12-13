"""SQL supplemental checks use public evidence and distinguish plausible regressions."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import replace
import unittest

from upkeepbench.lab.apps.sql import build
from upkeepbench.lab.execute import execute
from upkeepbench.lab.guest import canonical
from upkeepbench.lab.spec import LAYERS
from upkeepbench.lab.stress_sql import extra


class SQLStressTests(unittest.TestCase):
    def test_both_branches_covered_from_notes_alone(self):
        branches = {
            "sql_appointments": ("session", "visitors", "staff"),
            "sql_stock": ("section", "dispatch", "annex"),
            "sql_tariffs": ("account", "parcel", "depot"),
        }
        for seed in (0, 1, 42, 713):
            for ep in build(seed):
                with self.subTest(seed=seed, family=ep.family, variant=ep.variant):
                    original = deepcopy(ep)
                    probes = extra(ep)
                    self.assertEqual(ep, original)
                    notes = {k: v for k, v in ep.files.items() if k not in LAYERS}
                    self.assertEqual(probes, extra(replace(ep, files=notes, reference={}, checks=[])))
                    axis, main, legacy = branches[ep.family]
                    counts = Counter((c.request[axis], c.phase) for c in probes)
                    self.assertGreaterEqual(counts[main, "future"], 1)
                    self.assertGreaterEqual(counts[main, "recurrence"], 1)
                    self.assertGreaterEqual(counts[legacy, "protected"], 2)
                    self.assertNotIn("replay", {c.phase for c in probes})
                    combined = ep.checks + probes
                    self.assertEqual(len({c.name for c in combined}), len(combined))
                    self.assertEqual(len({canonical(c.request) for c in combined}), len(combined))

    def test_new_probes_detect_mutants_that_pass_the_original_suite(self):
        # The first priority assignment is the staff branch only. SQLite
        # permits multiple NULL receipts in the unchanged annex format.
        mutations = {
            "sql_appointments": ("received DESC, revision DESC", "received DESC, revision ASC"),
            "sql_stock": ("receipt TEXT,", "receipt TEXT UNIQUE,"),
            "sql_tariffs": ("sum(l.boxes * p.cents)", "sum(DISTINCT l.boxes * p.cents)"),
        }
        for ep in build(42):
            if ep.variant != "skill":
                continue
            with self.subTest(family=ep.family):
                correct = {**ep.files, **ep.reference}
                old, new = mutations[ep.family]
                self.assertIn(old, correct["skill.py"])
                mutant = {**correct, "skill.py": correct["skill.py"].replace(old, new, 1)}
                probes = extra(ep)
                checks = ep.checks + probes
                baseline = execute([(correct, c.request) for c in probes], "fixture")
                self.assertEqual(baseline, [{"value": c.expected} for c in probes])
                outputs = execute([(mutant, c.request) for c in checks], "fixture")
                self.assertTrue(all("value" in item for item in outputs), outputs)
                cut = len(ep.checks)
                self.assertEqual(outputs[:cut], [{"value": c.expected} for c in ep.checks])
                self.assertNotEqual(outputs[cut:], baseline)
