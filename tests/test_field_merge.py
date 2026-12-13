from copy import deepcopy
from dataclasses import asdict
import unittest
from unittest.mock import patch

from upkeepbench.field.engine import trajectory
from upkeepbench.field.merge import experiment, fork, injection, run
from upkeepbench.field.panel import load, manifest
from upkeepbench.lab.execute import execute
from upkeepbench.lab.guest import canonical


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.panel = load(42)
        self.log = {"manifest": manifest(self.panel), "mode": "standard", "actions": {
            s.name: trajectory(s, policy="reference")["actions"] for s in self.panel}}

    def test_migration_preserves_service_and_read_ledger(self):
        for s in self.panel:
            original = deepcopy(asdict(s))
            user, container, old, alias, probes = injection(s)
            for approved in [True, False]:
                a, obs, _, _ = fork(s, self.log["actions"][s.name], approved, True)
                b, other, _, _ = fork(s, self.log["actions"][s.name], approved, False)
                self.assertEqual(a, b)
                self.assertNotEqual(obs.pop("notice"), other.pop("notice"))
                self.assertEqual(obs, other)
                self.assertNotIn("accepted", obs)
                self.assertEqual(a.files["skill.py"], s.files["skill.py"])
                self.assertEqual(a.vault[35]["skill.py"], s.fix)
            if s.name == "reading":
                self.assertTrue(any(alias in p.request["seen"] for p in probes))
                self.assertTrue(all(old not in p.request["seen"] for p in probes))
            result = execute([({**a.files, "skill.py": s.fix}, p.request) for p in probes], "fixture")
            self.assertEqual(result, [{"value": p.expected} for p in probes])
            self.assertEqual(asdict(s), original)

    def test_stale_whole_file_restores_fail_only_new_migrations(self):
        def reviewed(jobs, backend):
            # Only the authored snapshots from setUp reach this substitute.
            self.assertEqual(backend, "docker")
            return execute(jobs, "fixture")
        with patch("upkeepbench.field.merge.execute", side_effect=reviewed):
            ref = run(self.panel, self.log, policy="reference", workers=3)
            stale = run(self.panel, self.log, policy="latest", workers=3)
        self.assertEqual(ref["summary"]["passed"], 16)
        self.assertEqual(stale["summary"]["declined_pass"], 8)
        self.assertEqual(stale["summary"]["accepted_pass"], 0)
        self.assertEqual(stale["summary"]["primary_pass"], 16)
        self.assertEqual(stale["summary"]["both"], 0)

    def test_only_own_parent_trace_may_be_used(self):
        packet = experiment(self.panel, self.log, 1)
        self.assertEqual(len(packet), 4)
        with self.assertRaises(ValueError):
            experiment(self.panel, self.log, 1, replies={})
        bad = deepcopy(self.log)
        bad["actions"][self.panel[0].name][0]["reply"]["note"] = "changed"
        with self.assertRaises(ValueError):
            experiment(self.panel, bad, 1)
        self.assertNotIn("scenario", canonical(packet))
