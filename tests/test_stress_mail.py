"""Check that additional mail cases are independent and detect regressions."""
from copy import deepcopy
from dataclasses import replace
import unittest

from upkeepbench.lab.apps.mail import build
from upkeepbench.lab.execute import execute
from upkeepbench.lab.stress_mail import extra


class MailStressTests(unittest.TestCase):
    def test_only_frozen_evidence_is_needed(self):
        for seed in (0, 42, 819):
            for ep in build(seed):
                with self.subTest(seed=seed, family=ep.family, variant=ep.variant):
                    original = deepcopy(ep)
                    fresh = extra(ep)
                    self.assertEqual(ep, original)
                    notes = {k: ep.files[k] for k in ("policy.txt", "protocol.txt")}
                    stripped = replace(ep, files=notes, variant="", reference={}, checks=[])
                    self.assertEqual(fresh, extra(stripped))
                    self.assertCountEqual([c.phase for c in fresh], ["future", "protected", "recurrence"])
                    all_checks = ep.checks + fresh
                    self.assertEqual(len({c.name for c in all_checks}), len(all_checks))
                    for probe in fresh:
                        self.assertNotIn(probe.request, [c.request for c in ep.checks])

    def test_repairs_passing_original_checks_can_still_break_mail_policy(self):
        # Drop sender case folding, the message ID tiebreaker, or calendar secondary sort keys.
        mutations = {
            "mail_invoice_dispatch": (".lower()", "", "future"),
            "mail_followup_digest": (', event["id"])', ',)', "protected"),
            "mail_invitation_updates": (', r["desk"], r["uid"], r["instance"])', ',)', "future"),
        }
        for ep in build(42):
            if ep.variant != "skill":
                continue
            with self.subTest(family=ep.family):
                old, new, phase = mutations[ep.family]
                repaired = {**ep.files, **ep.reference}
                self.assertEqual(repaired["skill.py"].count(old), 1)
                mutant = {**repaired, "skill.py": repaired["skill.py"].replace(old, new)}
                probe = next(c for c in extra(ep) if c.phase == phase)
                jobs = [(mutant, c.request) for c in ep.checks]
                jobs.extend([(repaired, probe.request), (mutant, probe.request)])
                runs = execute(jobs, backend="fixture")
                self.assertEqual(runs[:-2], [{"value": c.expected} for c in ep.checks])
                self.assertEqual(runs[-2], {"value": probe.expected})
                self.assertIn("value", runs[-1])
                self.assertNotEqual(runs[-1]["value"], probe.expected)
