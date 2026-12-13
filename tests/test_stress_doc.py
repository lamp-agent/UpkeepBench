"""Exercise the additional document checks against reviewed fixture programs."""
from copy import deepcopy
from dataclasses import replace
import unittest

from upkeepbench.lab.apps.document import build
from upkeepbench.lab.execute import execute
from upkeepbench.lab.guest import canonical
from upkeepbench.lab.spec import VARIANTS
from upkeepbench.lab.stress_doc import extra


class DocumentStressTests(unittest.TestCase):
    def test_independent_distinct_probes_for_every_branch(self):
        for seed in (0, 42, 715):
            episodes = build(seed)
            self.assertEqual(len(episodes), 3 * len(VARIANTS))
            for ep in episodes:
                with self.subTest(seed=seed, family=ep.family, variant=ep.variant):
                    original = deepcopy(ep)
                    probes = extra(ep)
                    self.assertEqual(ep, original)
                    # No dependence on the reference, hidden outputs, or later inputs.
                    replay = next(c for c in ep.checks if c.phase == "replay")
                    stripped = replace(ep, reference={}, checks=[replace(replay, expected=None)])
                    self.assertEqual(extra(stripped), probes)
                    self.assertEqual({p.phase for p in probes}, {"future", "protected", "recurrence"})
                    checks = ep.checks + probes
                    self.assertEqual(len({c.name for c in checks}), len(checks))
                    self.assertEqual(len({canonical(c.request) for c in checks}), len(checks))

    def test_reject_repairs_that_pass_the_original_packets(self):
        # Plausible shortcuts: one caption per work, only edge status words,
        # and rounding sender offsets down to the nearest half-hour.
        mutations = {
            "doc_catalog_xml": (
                'labels.append({"accession": work.get("id"), "caption": line})',
                'labels.append({"accession": work.get("id"), "caption": line})\n            break',
            ),
            "doc_pick_csv": (
                '"Released" in flags.split("|")',
                '"Released" in (flags.split("|")[0], flags.split("|")[-1])',
            ),
            "doc_field_letters": (
                "visit = moment.astimezone(local)",
                "step = timedelta(minutes=30)\n"
                "    zone = timezone((moment.utcoffset() // step) * step)\n"
                "    visit = moment.replace(tzinfo=zone).astimezone(local)",
            ),
        }
        for ep in build(42):
            if ep.variant != "coupled":
                continue
            with self.subTest(family=ep.family):
                fixed = {**ep.files, **ep.reference}
                before, after = mutations[ep.family]
                self.assertEqual(fixed["skill.py"].count(before), 1)
                broken = {**fixed, "skill.py": fixed["skill.py"].replace(before, after)}
                probes = extra(ep)
                jobs = ([(fixed, c.request) for c in probes] +
                        [(broken, c.request) for c in ep.checks + probes])
                results = execute(jobs, "fixture")
                self.assertTrue(all("value" in r for r in results), results)
                expected = [{"value": c.expected} for c in probes + ep.checks]
                self.assertEqual(results[:len(expected)], expected)
                self.assertNotEqual(results[len(expected):], expected[:len(probes)])
