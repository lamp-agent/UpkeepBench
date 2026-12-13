"""Offline replay using the prior public format archives and synthetic new replies only."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical
from upkeepbench.methods import availability as av, formatting
from upkeepbench.watch.study import read


ROOT = Path(__file__).resolve().parents[1] / "studies"
ORIGINAL = ROOT / "watch-v0.5"
STUDY = ROOT / "methods-v0.6"


def reply(*actions, note=""):
    return dict(content=canonical(dict(actions=list(actions), note=note)), finish="stop",
                usage=dict(prompt_tokens=800, completion_tokens=4, elapsed_ms=1))


class AvailabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        guard = patch("subprocess.run", side_effect=AssertionError("offline replay only"))
        guard.start()
        cls.addClassCleanup(guard.stop)
        cls.spec = av.design(ORIGINAL)
        cls.old = {k: read(STUDY / (k + ".json")) for k in av.MODELS}
        cls.archives = {}
        cls.calls = {}
        for label in av.MODELS:
            server = Mock(meta=cls.old[label]["identity"])
            server.spec = hash_value(cls.spec)

            def submit(tag, payload):
                if tag.endswith("-schema"):
                    return reply(dict(op="restore_skill"))
                return reply(dict(op="write", file="skill.py", text="synthetic change"))

            server.call.side_effect = submit
            with patch("builtins.print"):
                av.collect(ORIGINAL, label, server)
            server.finish.assert_called_once()
            cls.calls[label] = server.call.call_args_list
            cls.archives[label] = dict(identity=server.meta, specification=server.spec,
                                       **server.finish.call_args.kwargs)

    def test_design_binds_prior_data_and_removes_only_restores(self):
        self.assertEqual(self.spec["archives"], {k: hash_value(v) for k, v in self.old.items()})
        self.assertEqual(self.spec["decision_count"], 80)
        self.assertEqual(self.spec["schema"], formatting.FORMAT)
        expected = deepcopy(formatting.FORMAT)
        options = expected["json_schema"]["schema"]["properties"]["actions"]["items"]["oneOf"]
        self.assertEqual([op["properties"]["op"]["const"] for op in options],
                         ["replace", "write", "restore_all", "restore_skill"])
        del options[2:]
        self.assertEqual(self.spec["dynamic"], expected)
        errors = Counter(r["arms"]["schema"]["error"] for a in self.old.values() for r in a["rows"]
                         if not r["arms"]["schema"]["valid"])
        self.assertEqual(errors, {"no backup available": 124})

    def test_eligibility_requires_visible_listing_and_agreement(self):
        snapshots = list(formatting.snapshots(ORIGINAL, "granite"))
        for _, _, event, body, _, backup in snapshots:
            self.assertEqual(av.visible_backup(body), backup is not None)
            self.assertEqual(backup is not None, event["day"] == 60)
        for present in (True, False):
            bad = next(item for item in snapshots if (item[-1] is not None) == present)
            mismatch = (*bad[:-1], None if present else {"skill.py": "hidden"})
            respond = Mock()
            with patch.object(formatting, "snapshots", return_value=[mismatch]):
                with self.assertRaisesRegex(ValueError, "listing"):
                    av.experiment(ORIGINAL, "granite", respond)
            respond.assert_not_called()

    def test_fresh_pairs_on_identical_visible_requests_with_five_starts_each(self):
        for label, calls in self.calls.items():
            self.assertEqual(len(calls), 160)
            rows = self.archives[label]["rows"]
            self.assertEqual(len(rows), 80)
            expected = [r for r in self.old[label]["rows"] if r["day"] != 60]
            seen = Counter()
            it = iter(calls)
            for old, row in zip(expected, rows, strict=True):
                family, key = row["family"], row["key"]
                self.assertEqual((family, key, row["original"]), (old["family"], old["key"], old["original"]))
                first = (sum(seen[family, arm] for arm in av.ARMS) + int(hash_value([family, label])[:2], 16)) % 2
                order = ["dynamic", "schema"] if first else ["schema", "dynamic"]
                self.assertEqual(row["order"], order)
                seen[family, order[0]] += 1
                payloads = {}
                for arm in order:
                    tag, body = next(it).args
                    self.assertEqual(tag, f"{family}-{key}-{arm}")
                    self.assertEqual(hash_value(body), row["arms"][arm]["request"])
                    payloads[arm] = body
                self.assertEqual(payloads["dynamic"], {**payloads["schema"], "response_format": av.DYNAMIC})
                self.assertEqual(hash_value(payloads["schema"]), old["arms"]["schema"]["request"])
                self.assertNotIn("synthetic change", canonical(payloads))
            self.assertEqual(len(seen), 16)
            self.assertEqual(set(seen.values()), {5})

    def test_check_both_models_replays_without_new_files(self):
        files = {STUDY / "availability-design.json": self.spec,
                 **{STUDY / f"{k}-availability.json": v for k, v in self.archives.items()}}

        def substitute(path):
            return files[path] if path in files else read(path)

        with patch.object(av, "read", side_effect=substitute):
            stats = av.check(STUDY, ORIGINAL)
        self.assertEqual(set(stats), {"coder", "granite"})
        for label, report in stats.items():
            unique = {r["original"] for r in self.archives[label]["rows"]}
            self.assertLess(len(unique), 80)
            self.assertEqual(report["first"]["n"], len(unique))
            self.assertEqual(len(report["families"]), 8)
            for part in (report["overall"], report["first"], *report["families"].values()):
                n = part["n"]
                self.assertEqual(part["improved"], n)
                self.assertEqual(part["schema"]["errors"], {"no backup available": n})
                self.assertEqual(part["schema"]["edits"], 0)
                self.assertEqual(part["dynamic"]["edits"], n)
                self.assertEqual(part["dynamic"]["tokens"], 4 * n)
                self.assertEqual(part["delta"], 1)

    def test_agreement_ignores_timing_and_first_occurrence_counts_once(self):
        old = [r for r in self.old["coder"]["rows"] if r["day"] != 60]
        rows = deepcopy(self.archives["coder"]["rows"])
        for prev, row in zip(old, rows, strict=True):
            current = row["arms"]["schema"] = deepcopy(prev["arms"]["schema"])
            current["record"]["usage"]["elapsed_ms"] += 1
        rows[-1]["arms"]["schema"]["record"]["finish"] = "changed"
        report = av.analysis(rows, old)
        self.assertEqual(report["matches"]["schema"], 79)
        self.assertEqual(report["overall"]["both"], 8)
        self.assertEqual(report["overall"]["improved"], 72)
        duplicate = deepcopy(rows[0])
        duplicate["arms"]["dynamic"]["valid"] = False
        self.assertEqual(av.analysis([*rows, duplicate], old)["first"], report["first"])

    def test_no_calls_with_stale_provenance(self):
        for meta, spec in (({}, hash_value(self.spec)), (self.old["coder"]["identity"], "changed")):
            server = Mock(meta=meta)
            server.spec = spec
            with self.assertRaises(ValueError):
                av.collect(ORIGINAL, "coder", server)
            server.call.assert_not_called()
            server.finish.assert_not_called()

    def test_replay_rejects_missing_reordered_or_manipulated_pairs(self):
        rows = self.archives["coder"]["rows"]
        bad = deepcopy(rows)
        bad[0]["arms"]["dynamic"]["state"] = "wrong"
        dropped = deepcopy(rows)
        del dropped[0]["arms"]["schema"]
        with patch.object(av, "eligible", return_value=av.eligible(ORIGINAL, "coder")):
            for invalid in (rows[:-1], rows[::-1], rows + rows[:1], bad, dropped):
                with self.assertRaises(ValueError):
                    av.verify(ORIGINAL, "coder", invalid)
