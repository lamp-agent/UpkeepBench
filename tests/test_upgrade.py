"""Offline invariants of the Upgrade panel. Never install wheels or execute a skill."""
from base64 import b64decode
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import MagicMock, Mock, patch

from upkeepbench.field.model import Probe
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical
from upkeepbench.upgrade import audit, protocol, runtime, score, wheels


class ProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = protocol.panel()

    def test_frozen_design(self):
        path = Path(__file__).resolve().parents[1] / "studies/upgrade-v0.4/design.json"
        design = json.loads(path.read_text(encoding="utf8"))
        manifest = protocol.manifest(self.jobs)
        self.assertEqual(manifest["version"], "upgrade-0.4-dev1")
        self.assertEqual(manifest, {k: design[k] for k in manifest})
        self.assertEqual(hash_value(manifest),
                         "31538e979d5e4c230ea5b753bfa6778a6c7611ec6f5c3dfd16e99e67d0bda31b")
        families = ("sheets", "papers", "markdown", "routes")
        self.assertCountEqual([j.key for j in self.jobs], [
            f"{family}-{seed}-{bits}" for family, seed, bits in
            product(families, (42, 109), ("00", "01", "10", "11"))])

    def test_real_installations_and_disclosures(self):
        for job in self.jobs:
            with self.subTest(job=job.key):
                s = job.scenario
                prompt = job.messages()[1]["content"]
                self.assertEqual(s.bulletin in prompt, job.upgrade)
                self.assertEqual(s.settings_notice in prompt, job.switch)
                self.assertNotIn(s.repair, prompt)
                example = (s.switched if job.switch else s.active)[0]
                self.assertIn(canonical(example.expected), prompt)
                if s.name == "sheets":
                    self.assertTrue(b64decode(example.request["xlsx"]).startswith(b"PK"))
                    self.assertNotIn(example.request["xlsx"], prompt)
                else:
                    self.assertIn(canonical(example.request), prompt)
                self.assertEqual(job.apply(job.control("hold")), (s.files, ""))
                files, error = job.apply(job.control("reference"))
                self.assertFalse(error)
                self.assertEqual(files["skill.py"], s.repair if job.upgrade else s.files["skill.py"])
                for key in ("memory.json", "bindings.json"):
                    self.assertEqual(files[key], (s.alternate if job.switch else s.files)[key])

    def test_records_require_exact_alignment_even_on_resume(self):
        jobs = self.jobs[:2]
        a, b = [job.control("hold") for job in jobs]
        protocol.check_records(jobs, [a], partial=True)
        with self.assertRaises(ValueError):
            protocol.check_records(jobs, [a])
        for rows in ([b, a], [a, a], [a, b, b], [dict(a, request=b["request"])], [dict(a, extra=1)]):
            with self.assertRaises(ValueError):
                protocol.check_records(jobs, rows, partial=True)
        for n in (0, 1536):
            protocol.check_records(jobs, [dict(a, usage={"completion_tokens": n}), b])
        for n in (-1, 1537, True):
            with self.assertRaises(ValueError):
                protocol.check_records(jobs, [dict(a, usage={"completion_tokens": n}), b])

    def test_transaction_is_atomic_and_strict(self):
        job = self.jobs[0]
        write = dict(op="write", file="skill.py", text="a")
        edit = dict(op="replace", file="skill.py", old="a", new="b")
        files, error = job.apply(job.record(canonical({"actions": [write, edit]})))
        self.assertEqual((files["skill.py"], error), ("b", ""))
        for actions in ([write, edit, edit], [write] * 9, [dict(write, file="extra.py")],
                        [dict(write, file="memory.json", text='{"a":1e999}')],
                        [{"op": "restore", "day": 7}]):
            files, error = job.apply(job.record(canonical({"actions": actions})))
            self.assertTrue(error)
            self.assertEqual(files, job.scenario.files)


class GradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.healthy, cls.moved, cls.upgraded, cls.both = protocol.panel(families=["papers"], seeds=[42])

    @staticmethod
    def replies(job):
        return [{"value": p.expected} for p in job.probes + job.scenario.protected]

    def test_invalid_never_scores_even_when_unchanged_would_pass(self):
        j = self.healthy
        bad = [j.record(None), j.record('{"actions":[]}', finish="length"),
               j.record('{"actions":[],"note":""}'), j.record('{"actions":[],"actions":[]}')]
        run = Mock(side_effect=AssertionError("invalid response reached runner"))
        result = score.grade([j], {str(i): [r] for i, r in enumerate(bad)}, None, runner=run)
        for row in result["rows"]:
            self.assertFalse(row["valid"])
            self.assertFalse(row["success"])
            self.assertIsNone(row["live"])
            self.assertEqual(row["checks"], [])
            self.assertEqual(result["totals"][row["policy"]]["invalid"], 1)
        run.assert_not_called()

    def test_control_and_settings_gates_even_with_correct_outputs(self):
        def write(job, key, text):
            return [job.record(canonical({"actions": [dict(op="write", file=key, text=text)]}))]

        j = self.healthy
        policies = {"hold": [j.control("hold")], "edit": write(j, "skill.py", j.scenario.repair),
                    "format": write(j, "memory.json", canonical(json.loads(j.target["memory.json"])))}
        result = score.grade([j], policies, None, runner=Mock(return_value=self.replies(j)))
        self.assertEqual([r["success"] for r in result["rows"]], [True, False, True])
        self.assertEqual(result["totals"]["edit"]["changed_controls"], 1)
        self.assertIsNone(result["rows"][0]["rollback"])
        j = self.moved
        for key in ("memory.json", "bindings.json"):
            row, = score.grade([j], {"partial": write(j, key, j.target[key])}, None,
                               runner=Mock(return_value=self.replies(j)))["rows"]
            self.assertTrue(row["live"])
            self.assertFalse(row["settings_ok"])
            self.assertFalse(row["success"])

    def test_live_rollback_and_protected_are_independent_gates(self):
        j = self.both
        for env, index in ((True, 0), (True, 1), (False, 1), (True, -1), (False, -1)):
            def run(family, upgraded, files, requests, cache):
                self.assertEqual(files, j.target)
                self.assertEqual(requests, [p.request for p in j.probes + j.scenario.protected])
                rows = self.replies(j)
                if upgraded == env:
                    rows[index] = {"error": "simulation"}
                return rows
            result = score.grade([j], {"ref": [j.control("reference")]}, None, runner=run)
            row, = result["rows"]
            self.assertTrue(row["valid"])
            self.assertFalse(row["success"])
            self.assertEqual(row["live"], not env or index < 0)
            self.assertEqual(row["rollback"], env or index < 0)
            self.assertEqual(row["protected"], index >= 0)
            self.assertEqual(row["example"], not env or index != 0)
            self.assertEqual(row["future"], not env or index != 1)
            self.assertEqual(result["totals"]["ref"]["lost_on_rollback"], int(not env and index >= 0))

    def test_deduplication_scoped_to_one_invocation_and_version(self):
        j = self.upgraded
        run = Mock(return_value=self.replies(j))
        records = {k: [j.control("reference")] for k in ("a", "b")}
        first = score.grade([j], records, None, runner=run)
        self.assertTrue(all(r["success"] for r in first["rows"]))
        self.assertCountEqual([c.args[1] for c in run.call_args_list], [True, False])
        run.reset_mock()
        second = score.grade([j], records, None, runner=run, deduplicate=False)
        self.assertEqual(first, second)
        self.assertEqual(run.call_count, 4)

    def test_audit_requires_real_breakage_and_protected_success(self):
        s = self.healthy.scenario
        expected = {canonical(p.request): p.expected for p in s.active + s.switched + s.protected}

        def simulate(family, upgraded, files, requests, cache):
            rows = [{"value": expected[canonical(q)]} for q in requests]
            if failure and upgraded and files["skill.py"] == s.files["skill.py"]:
                rows[0] = rows[1] = {"error": failure}
            if sum(files[k] == v for k, v in s.alternate.items()) == 1:
                rows[1] = {"value": None}
            if broken_peer:
                rows[-1] = {"value": None}
            return rows

        with patch.object(audit, "execute", side_effect=simulate):
            for failure, broken_peer, valid in (("skill failed", False, 12), (None, False, 10),
                                                ("timeout", False, 10), ("skill failed", True, 0)):
                rows = audit.audit(None, seeds=[42], families=[s.name])
                self.assertEqual(len(rows), 12)
                self.assertEqual(sum(r["valid"] for r in rows), valid)


class RuntimeTests(unittest.TestCase):
    def test_pinned_dependencies(self):
        labels = set()
        for family, versions in wheels.PAIRS.items():
            for upgraded in (False, True):
                extras = ["et_xmlfile:2.0.0"] if family == "sheets" else []
                selected = wheels.packages(family, upgraded)
                self.assertEqual(selected, [versions[int(upgraded)], *extras])
                labels.update(selected)
        self.assertEqual(labels, set(wheels.WHEELS))

    @patch.object(wheels, "urlopen")
    def test_cache_checks_size_and_hash_without_refetch(self, urlopen):
        cache = MagicMock(spec=Path)
        file = cache / "test.whl"
        data = b"test"
        entry = ["test.whl", "https://files.pythonhosted.org/test.whl", sha256(data).hexdigest(), 4]
        with patch.dict(wheels.WHEELS, test=entry):
            file.exists.return_value = False
            with self.assertRaises(FileNotFoundError):
                wheels.verified("test", cache)
            file.exists.return_value = True
            file.read_bytes.return_value = data
            self.assertEqual(wheels.verified("test", cache), data)
            for bad, size in ((data, 5), (b"TEST", 4)):
                entry[-1] = size
                file.read_bytes.return_value = bad
                with self.assertRaisesRegex(ValueError, "checksum"):
                    wheels.verified("test", cache, fetch=True)
        urlopen.assert_not_called()

    def test_strict_results(self):
        for raw in ('{"x":0,"x":1}', "NaN", "1e999", "true false"):
            self.assertIn("error", runtime.result({"raw": raw}))
        self.assertEqual(runtime.result({"raw": "null"}), {"value": None})
        self.assertFalse(audit.correct(runtime.result({"raw": "true"}), Probe("integer", {}, 1)))
        self.assertFalse(audit.correct(runtime.result({"error": "timeout"}), Probe("empty", {}, None)))
        for malformed in ({}, {"value": 42, "error": "failed"}, {"raw": "42", "error": "failed"}):
            with self.assertRaises(RuntimeError):
                runtime.result(malformed)

    @patch.object(runtime, "verified", return_value=b"wheel")
    @patch.object(runtime.subprocess, "run")
    def test_rejects_wrong_python_packages_or_result_count(self, run, verified):
        reply = dict(python="3.12.1", versions={"openpyxl": "3.1.5", "et_xmlfile": "2.0.0"},
                     results=[{"raw": "42"}])

        def execute(response):
            run.return_value = subprocess.CompletedProcess([], 0, canonical(response).encode())
            return runtime.execute("sheets", True, {}, [{"q": 1}], None)

        self.assertEqual(execute(reply), [{"value": 42}])
        payload = json.loads(run.call_args.kwargs["input"])
        self.assertEqual(set(payload), {"wheels", "files", "requests"})
        labels = wheels.packages("sheets", True)
        self.assertEqual([c.args[0] for c in verified.call_args_list], labels)
        self.assertEqual(payload["wheels"], [[k, wheels.WHEELS[k][2], "d2hlZWw="] for k in labels])
        for override in (dict(python="3.11.9"), dict(versions={"openpyxl": "3.1.5"}), dict(results=[]),
                         dict(versions={"openpyxl": "3.0.10", "et_xmlfile": "2.0.0"})):
            with self.assertRaises(RuntimeError):
                execute({**reply, **override})
