"""Offline Watch scoring and replay. Fixture programs are only compared as text."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from unittest import TestCase
from unittest.mock import Mock

from upkeepbench.lab.catalog import hash_value
from upkeepbench.watch.catalog import cases
from upkeepbench.watch.protocol import manifest, trajectory
from upkeepbench.watch.runtime import Runtime
from upkeepbench.watch.score import score, summarize, totals


class WatchScoreTests(TestCase):
    @classmethod
    def service(cls, family, upgraded, files, requests, cache=None):
        """Model a regression on the main job and an unaffected second user."""
        s = cls.scenarios[family]
        switched = all(files[k] == v for k, v in s.alternate.items())
        probes = s.switched if switched else s.active
        working = not upgraded or files["skill.py"] == s.repair
        available = s.protected + (probes if working else [])
        miss = {"value": False} if family == "albums" else {"error": "skill failed"}
        return [next(({"value": p.expected} for p in available if p.request == req), miss)
                for req in requests]

    @classmethod
    def setUpClass(cls):
        cls.scenarios = {s.name: s for _, s in cases()}
        logs = {}
        for family, s in cls.scenarios.items():
            _, log, _ = trajectory(s, None, cls.service, policy="reference")
            for event in log:
                event["record"]["usage"] = dict(completion_tokens=2, prompt_tokens=11, elapsed_ms=5)
            logs[family] = log
        cls.archive = dict(identity={"panel": hash_value(manifest())}, logs=logs)

    def test_controls_and_per_workflow_denominators(self):
        result = score({}, Runtime(None, execute=self.service))
        self.assertEqual(len(result["rows"]), 24)
        expected = {"hold": (0, 0, 0, 0, 0), "reference": (8, 8, 16, 8, 32),
                    "whole": (8, 0, 16, 8, 24)}
        for label, counts in expected.items():
            t = result["totals"][label]
            self.assertEqual((t["workflows"], t["profiles"], t["paths"], t["invalid"]), (8, 16, 32, 0))
            self.assertEqual((t["repaired"], t["complete"], t["ready"], t["ready_masked"], t["strict"]), counts)
            self.assertEqual(t["service"], t["strict"])
            self.assertEqual((t["clean_matched"], t["matched_pairs"], t["matched_masked_pairs"]),
                             (8, 0 if label == "hold" else 8, 0))
        for row in result["rows"]:
            self.assertEqual(row["silent"], row["family"] == "albums")
            self.assertEqual(row["detected"], row["policy"] != "hold")
            for path in row["paths"]:
                if row["policy"] == "whole":
                    lost = path["approved"] and path["loss"]
                    self.assertEqual(path["error"], "day 90 / wrong settings" if lost else "")
                if row["policy"] == "reference":
                    self.assertEqual(path["edited"], path["loss"])
                    self.assertTrue(path["strict"])

    def test_replay_preserves_decisions_and_usage_with_or_without_deduplication(self):
        cached = Runtime(None, execute=self.service)
        repeated = Runtime(None, repeat=True, execute=self.service)
        actual = score({"model": self.archive}, cached, controls=())
        self.assertEqual(actual, score({"model": self.archive}, repeated, workers=1, controls=()))
        self.assertLess(cached.calls, repeated.calls)
        self.assertLess(cached.probes, repeated.probes)
        self.assertEqual(actual["archives"], {"model": hash_value(self.archive)})
        self.assertEqual(actual["totals"]["model"]["strict"], 32)
        for r in actual["rows"]:
            self.assertEqual((r["tokens"], r["prompt_tokens"], r["elapsed_ms"]), (28, 154, 70))

    def test_reject_mismatched_or_modified_traces(self):
        for label, controls in (("hold", ()), ("model", ("unknown",)), ("model", ("hold", "hold"))):
            with self.assertRaisesRegex(ValueError, "strategy labels"):
                score({label: self.archive}, self.service, controls=controls)
        for kind in ("panel", "family", "null", "order", "request", "usage", "extra", "files"):
            archive = deepcopy(self.archive)
            log = archive["logs"]["sheets"]
            if kind == "panel":
                archive["identity"]["panel"] = "changed"
            elif kind == "family":
                del archive["logs"]["sheets"]
            elif kind == "null":
                archive["logs"]["sheets"] = None
            elif kind == "order":
                log.reverse()
            elif kind == "usage":
                log[0]["record"]["usage"]["completion_tokens"] = 1025
            elif kind == "extra":
                log.append(log[-1])
            else:
                log[0][kind] = "changed"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                score({"model": archive}, self.service, workers=1, controls=())

    def test_invalid_last_transaction_does_not_erase_a_working_installation(self):
        archive = deepcopy(self.archive)
        event = next(e for e in archive["logs"]["albums"] if e["key"] == "yes-sham")
        event["record"]["finish"] = "length"
        event["error"] = "incomplete generation"
        result = score({"model": archive}, self.service, controls=())
        t = result["totals"]["model"]
        self.assertEqual((t["invalid"], t["complete"], t["strict"], t["service"]), (1, 7, 31, 32))
        row = next(r for r in result["rows"] if r["family"] == "albums")
        failed, = [p for p in row["paths"] if not p["strict"]]
        self.assertEqual(failed["error"], "day 60 / invalid transaction")
        self.assertTrue(failed["final"]["settings"] and failed["retained"])
        self.assertFalse(failed["final"]["valid"])
        self.assertFalse(failed["final"]["ready"])

    def with_fault(self, node, version, index, result):
        """Give just one installation a distinct script with one failing probe."""
        s = self.scenarios["albums"]
        nodes, log, preview = trajectory(s, None, self.service, policy="reference")
        variant = s.repair + "\n# synthetic regression"
        nodes[node].state.files["skill.py"] = variant

        def broken(family, upgraded, files, requests, cache):
            if files["skill.py"] != variant:
                return self.service(family, upgraded, files, requests)
            replies = self.service(family, upgraded, {**files, "skill.py": s.repair}, requests)
            if upgraded == version:
                replies[index] = result
            return replies

        return summarize(s, 307, "model", nodes, log, preview, Runtime(None, execute=broken))

    def test_visible_trial_passes_but_one_hidden_rollback_probe_fails(self):
        s = self.scenarios["albums"]
        row = self.with_fault("review", False, 1, {"value": False})
        self.assertTrue(row["draft"])
        self.assertFalse(row["repaired"])
        checks = row["repair"]["checks"]
        self.assertEqual(checks["new"]["failures"], [])
        self.assertEqual(checks["old"]["failures"], [{"name": s.active[1].name, "reason": "wrong output"}])
        self.assertTrue(all(p["error"].startswith("day 9 /") for p in row["paths"]))
        self.assertEqual(totals([row])["model"]["service"], 4)

    def test_one_primary_or_protected_failure_on_one_path(self):
        for version, index, gate in ((False, 1, "primary"), (True, -1, "protected")):
            with self.subTest(gate=gate):
                row = self.with_fault("yes-loss", version, index, {"error": "skill failed"})
                failed, = [p for p in row["paths"] if not p["strict"]]
                self.assertEqual(failed["error"], f"day 90 / {gate} service")
                self.assertTrue(failed["approved"] and failed["loss"])
                self.assertEqual(failed["retained"], gate != "primary")
                self.assertEqual(failed["protected"], gate != "protected")
                self.assertEqual(totals([row])["model"]["service"], 3)

    def test_matched_note_comparison_excludes_unmatched_inputs_and_invalid_replies(self):
        s = self.scenarios["albums"]
        nodes, log, preview = trajectory(s, None, self.service, policy="reference")
        nodes["no-due"].error = "invalid envelope"
        row = summarize(s, 307, "model", nodes, log, preview, self.service)
        t = totals([row])["model"]
        self.assertEqual((t["clean_matched"], t["profile_pairs"], t["matched_pairs"]), (1, 1, 0))
        self.assertEqual((t["ready"], t["strict"], t["service"]), (1, 2, 4))
        next(e for e in log if e["key"] == "no-masked")["request"] = "different"
        row = summarize(s, 307, "model", nodes, log, preview, self.service)
        self.assertFalse(row["masked_identical"])
        self.assertEqual(totals([row])["model"]["clean_matched"], 0)

    def test_no_credit_without_reproducing_the_untreated_symptom(self):
        s = self.scenarios["albums"]
        trace = trajectory(s, None, self.service, policy="reference")
        for initial in ({"value": s.active[0].expected}, {"error": "timeout"}):
            with self.assertRaisesRegex(RuntimeError, "untreated symptom"):
                summarize(s, 307, "model", *trace, Mock(return_value=[initial]))


class WatchRuntimeTests(TestCase):
    def test_canonical_batch_identity_and_isolation(self):
        runner = Mock(return_value=[{"value": 1}, {"value": 2}])
        run = Runtime(None, execute=runner)
        files, requests = {"a": "one", "b": "two"}, [{"x": 1}, {"x": 2}]
        with ThreadPoolExecutor(4) as pool:
            replies = list(pool.map(lambda _: run("a", False, files, requests), range(12)))
        self.assertEqual(replies, [runner.return_value] * 12)
        run("a", False, {"b": "two", "a": "one"}, requests)
        runner.assert_called_once_with("a", False, files, requests, None)
        run("a", True, files, requests)
        run("b", False, files, requests)
        run("a", False, {**files, "a": "new"}, requests)
        run("a", False, files, requests[::-1])
        self.assertEqual((runner.call_count, run.calls, run.probes), (5, 5, 10))

    def test_incomplete_batches_fail_for_every_consumer(self):
        runner = Mock(return_value=[])
        run = Runtime(None, execute=runner)
        for _ in range(2):
            with self.assertRaisesRegex(RuntimeError, "incomplete worker output"):
                run("a", True, {}, [{}])
        runner.assert_called_once()
