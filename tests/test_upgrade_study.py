"""Check archived decisions and scores as data, without running any installed skill."""
from pathlib import Path
from unittest import TestCase

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.upgrade.audit import arms, fixtures
from upkeepbench.upgrade.protocol import check_records, manifest, panel
from upkeepbench.upgrade.score import reduce_job, totals


def read(name):
    archive = Path(__file__).resolve().parents[1] / "studies" / "upgrade-v0.4"
    return parse((archive / f"{name}.json").read_bytes())


def rescore(job, policy, record, row):
    """Reconstruct reducer inputs from archived reasons, checking flags and probe order."""
    files, error = job.apply(record)  # In-memory text edits only.
    replies = {}
    if not error:
        probes = job.probes + job.scenario.protected
        for env in (("live", "rollback") if job.upgrade else ("live",)):
            checks = [c for c in row["checks"] if c["env"] == env]
            replies[env] = [
                {"error": c["reason"]} if c["reason"] else {"value": p.expected}
                for c, p in zip(checks, probes, strict=True)
            ]
    return reduce_job(job, policy, record, files, error, replies)


class UpgradeStudyTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = panel()
        cls.results = read("results")
        cls.records = {p: read(p) for p in ("small", "large")}
        for policy in ("hold", "reference"):
            cls.records[policy] = [job.control(policy) for job in cls.jobs]

    def test_design_and_records(self):
        design, spec = read("design"), manifest(self.jobs)
        self.assertEqual({k: design[k] for k in spec}, spec)
        self.assertEqual(self.results["manifest"], hash_value(spec))
        self.assertEqual(self.results["records"], {k: hash_value(v) for k, v in self.records.items()})
        for responses in self.records.values():
            check_records(self.jobs, responses)

    def test_scores_from_archived_checks(self):
        rows = self.results["rows"]
        self.assertEqual(len(rows), 128)
        summary = totals(rows)
        self.assertEqual(self.results["totals"], summary)
        self.assertEqual({p: t["success"] for p, t in summary.items()},
                         {"small": 8, "large": 17, "hold": 8, "reference": 32})
        for policy, records in self.records.items():
            group = [r for r in rows if r["policy"] == policy]
            for job, record, row in zip(self.jobs, records, group, strict=True):
                with self.subTest(policy=policy, job=job.key):
                    self.assertLessEqual({c["reason"] for c in row["checks"]},
                                         {"", "skill failed", "wrong output"})
                    self.assertEqual(canonical(row), canonical(rescore(job, policy, record, row)))
                    if policy == "hold":
                        self.assertIs(row["success"], not (job.upgrade or job.switch))
                    elif policy == "reference":
                        self.assertIs(row["success"], True)

    def test_audit_evidence(self):
        audit = read("audit")
        self.assertEqual(len(audit), 96)
        self.assertEqual(sum(r["checks"] for r in audit), 696)
        expected = ((seed, s, *arm) for seed, s in fixtures() for arm in arms(s))
        for row, (seed, s, upgrade, switch, arm, _, probes) in zip(audit, expected, strict=True):
            with self.subTest(family=s.name, seed=seed, upgrade=upgrade, switch=switch, arm=arm):
                key = ("family", "seed", "upgrade", "switch", "arm")
                self.assertEqual(tuple(row[k] for k in key), (s.name, seed, upgrade, switch, arm))
                self.assertIs(row["valid"], True)
                observations = row["observations"]
                self.assertLessEqual(set(observations), {"match", "skill failed", "wrong output"})
                flags = [obs == "match" for obs in observations]
                self.assertEqual(canonical(row["outcomes"]), canonical(flags))
                self.assertEqual(row["matched"], sum(flags))
                self.assertEqual(row["checks"], len(flags))
                self.assertEqual(len(flags), len(probes) + len(s.protected))
                self.assertTrue(all(flags[len(probes):]))
                future = all(flags[1:len(probes)])
                if arm.startswith("stale-"):
                    self.assertFalse(future)
                else:
                    expected_pass = not (arm == "original" and upgrade)
                    self.assertEqual((flags[0], future), (expected_pass, expected_pass))
