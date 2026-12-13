"""Exercise transfer with synthetic replies only, without executing any skill."""
from copy import deepcopy
from dataclasses import replace
from threading import get_ident
import unittest
from unittest.mock import patch

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.methods import transfer
from upkeepbench.watch.catalog import PAIRS, cases
from upkeepbench.watch.evidence import Recorder, Recorded
from upkeepbench.watch.protocol import manifest, trajectory


class Service:
    """Index expected replies by generated configuration and request, never by candidate code."""
    def __init__(self):
        self.index, self.original, self.calls = {}, {}, []
        for seed in (307, 1319, 2237):
            for _, s in cases(seed):
                for switched, main in ((False, s.active), (True, s.switched)):
                    settings = s.alternate if switched else s.files
                    keys = (s.name, settings["memory.json"], settings["bindings.json"])
                    if seed == 307 and not switched:
                        self.original[s.name] = keys
                    self.index[keys] = seed, switched, s, {
                        canonical(p.request): p for p in main + s.protected}

    def __call__(self, family, new, files, requests):
        keys = family, files["memory.json"], files["bindings.json"]
        # The service can still return correct values despite a corrupted settings file.
        if files["bindings.json"] == "{}":
            keys = self.original[family]
        seed, switched, s, probes = self.index[keys]
        skill = files["skill.py"]
        self.calls.append((family, get_ident(), seed, switched, new, skill))
        rows = []
        for req in requests:
            p = probes[canonical(req)]
            if new and skill == s.files["skill.py"]:
                rows.append({"error": "skill failed"})
            elif (not new and p == s.protected[-1] and
                  ((seed == 307 and skill == "original regression")
                   or (seed == 2237 and switched and skill == "transfer regression"))):
                rows.append({"error": "skill failed"})
            else:
                rows.append({"value": p.expected})
        return rows


def archive(service, code, invalid=False):
    def actor(key, request):
        edits = []
        if key in ("update", "yes-due", "no-due"):
            edits = [dict(op="write", file="skill.py", text=code if key == "update" else "later")]
        if key == "review" and code == "settings regression":
            edits = [dict(op="write", file="bindings.json", text="{}")]
        return dict(content=canonical(dict(actions=edits, note="")),
                    finish="length" if invalid and key == "review" else "stop",
                    usage=dict(prompt_tokens=1, completion_tokens=1, elapsed_ms=1))

    return dict(identity=dict(panel=hash_value(manifest())),
                logs={s.name: trajectory(s, actor, service)[1] for _, s in cases()})


class TransferTests(unittest.TestCase):
    def test_frozen_program_profiles_counts_and_evidence(self):
        service = Service()
        records = {k: archive(service, k) for k in ("transfer regression", "good")}
        service.calls.clear()
        recorder = Recorder(service)
        report = transfer.evaluate(records, recorder)
        self.assertEqual(len(report["rows"]), 24)
        for label, n in (("good", 8), ("transfer regression", 0), ("reference", 8)):
            self.assertEqual(report["totals"][label], dict(
                workflows=8, eligible=8, passed=n, unique_requests=146, new_requests=146))
        for family in PAIRS:
            calls = [c for c in service.calls if c[0] == family]
            self.assertEqual(len({c[1] for c in calls}), 1)
            self.assertEqual([c[2:5] for c in calls if c[2] != 307 and c[5] == "good"],
                             [(seed, switch, new) for seed in (1319, 2237)
                              for switch in (False, True) for new in (True, False)])
            self.assertNotIn("later", [c[5] for c in calls])
        target = {s.name: s for _, s in cases(2237)}
        for row in report["rows"]:
            if row["policy"] == "transfer regression":
                first, second = row["seeds"]
                self.assertTrue(first["passed"])
                self.assertTrue(second["active"]["ready"])
                self.assertFalse(second["passed"])
                failures = second["switched"]["checks"]["old"]["failures"]
                self.assertEqual(failures, [dict(name=target[row["family"]].protected[-1].name,
                                                 reason="skill failed")])
        replay = Recorded(parse(canonical(recorder.export())))
        self.assertEqual(transfer.evaluate(parse(canonical(records)), replay, workers=1), report)
        replay.finish()

    def test_rollback_protected_settings_and_invalid_transaction_gate(self):
        service = Service()
        records = {"regression": archive(service, "original regression"),
                   "settings": archive(service, "settings regression"),
                   "invalid": archive(service, "invalid", invalid=True)}
        service.calls.clear()
        report = transfer.evaluate(records, service)
        for r in report["rows"]:
            if r["policy"] == "reference":
                self.assertTrue(r["passed"])
                continue
            self.assertFalse(r["eligible"])
            self.assertFalse(r["passed"])
            self.assertEqual(r["seeds"], [])
            self.assertEqual(report["totals"][r["policy"]]["new_requests"], 0)
            self.assertEqual(r["source"]["valid"], r["policy"] != "invalid")
            self.assertEqual(r["source"]["settings"], r["policy"] != "settings")
            self.assertEqual(r["source"]["protected"], r["policy"] != "regression")
        bad = {"original regression", "settings regression", "invalid"}
        self.assertFalse(any(c[2] != 307 and c[5] in bad for c in service.calls))

    def test_distinct_requests_exclude_original_and_deduplicate_between_seeds(self):
        def overlap(seed):
            for _, s in cases(seed):
                if seed == 2237 and s.name in ("albums", "labels"):
                    other = 1319 if s.name == "albums" else 307
                    _, s = next(cases(other, [s.name]))
                yield seed, s

        with patch.object(transfer, "cases", overlap):
            report = transfer.evaluate({}, Service())
        rows = {r["family"]: r for r in report["rows"]}
        self.assertEqual(rows["albums"]["unique_requests"], 7)
        self.assertEqual(rows["albums"]["new_requests"], 7)
        self.assertEqual(rows["labels"]["unique_requests"], 14)
        self.assertEqual(rows["labels"]["new_requests"], 7)
        self.assertEqual(rows["labels"]["seeds"][1]["new_requests"], 0)

    def test_reject_changed_programs_before_running_and_tampered_log(self):
        service = Service()
        for which in ("skill.py", "repair"):
            def changed(seed):
                for n, s in cases(seed):
                    if seed == 2237 and s.name == "labels":
                        s = (replace(s, repair="different") if which == "repair" else
                             replace(s, files={**s.files, "skill.py": "different"}))
                    yield n, s

            with patch.object(transfer, "cases", changed), self.assertRaisesRegex(ValueError, "program"):
                transfer.evaluate({}, service)
            self.assertFalse(service.calls)
        a = archive(service, "good")
        b = deepcopy(a)
        b["logs"]["albums"][-1]["files"] = "tampered"
        with self.assertRaisesRegex(ValueError, "trace"):
            transfer.evaluate({"candidate": b}, service)
        a["identity"]["panel"] = "different"
        with self.assertRaisesRegex(ValueError, "panel"):
            transfer.evaluate({"candidate": a}, service)
