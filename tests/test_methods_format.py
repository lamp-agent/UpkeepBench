"""Replay public Watch observations. New paired completions are entirely synthetic."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from upkeepbench.field.engine import State
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical
from upkeepbench.methods import formatting as fmt
from upkeepbench.watch.catalog import cases
from upkeepbench.watch.protocol import Decision, apply, body
from upkeepbench.watch.study import KEYS, read


STUDY = Path(__file__).resolve().parents[1] / "studies" / "watch-v0.5"


def record(*actions, note="", finish="stop", tokens=3):
    return dict(content=canonical(dict(actions=list(actions), note=note)), finish=finish,
                usage=dict(prompt_tokens=100, completion_tokens=tokens, elapsed_ms=1))


def synthetic(family, key, arm, payload):
    # Repeat the four possible acceptance pairs in temporal order.
    accepted = KEYS.index(key) % 4 in ((2, 3) if arm == "json" else (1, 3))
    return record(dict(op="write", file="skill.py", text="synthetic " + arm), note="new note",
                  finish="stop" if accepted else "length", tokens=3 if arm == "json" else 5)


class FormatTests(unittest.TestCase):
    def setUp(self):
        guard = patch("subprocess.run", side_effect=AssertionError("no candidate execution"))
        guard.start()
        self.addCleanup(guard.stop)

    def test_distinct_parents_mask_and_blind_recovery(self):
        _, s = next(cases(families=["albums"]))
        nodes = {}
        for key in KEYS:
            files = {**s.files, "skill.py": "only in " + key, "memory.json": canonical({"from": key})}
            nodes[key] = Decision(key, State(files, "note from " + key), "", [])
        before = deepcopy(nodes)
        start, backup = fmt.prior(s, nodes, "start")
        self.assertEqual(start, State(s.files))
        self.assertIsNot(start.files, s.files)
        self.assertIsNone(backup)
        for child, parent in (("update", "start"), ("review", "update"), ("proposal", "review"),
                              ("yes", "proposal"), ("no", "proposal")):
            self.assertEqual(fmt.prior(s, nodes, child), (nodes[parent].state, None))
        for prefix in ("yes", "no"):
            self.assertEqual(fmt.prior(s, nodes, prefix + "-due"), (nodes[prefix].state, None))
            masked, backup = fmt.prior(s, nodes, prefix + "-masked")
            self.assertEqual(masked, State(nodes[prefix].state.files, ""))
            self.assertIsNone(backup)
            for suffix in ("-sham", "-loss"):
                state, backup = fmt.prior(s, nodes, prefix + suffix)
                due = deepcopy(nodes[prefix + "-due"].state)
                if suffix == "-loss":
                    due.files["skill.py"] = s.files["skill.py"]
                self.assertEqual(state, due)
                self.assertEqual(backup, nodes["review"].state.files)
                prompt = body(s, state, 60, backup=backup)["messages"][1]["content"]
                self.assertIn("Day 9 backup", prompt)
                self.assertNotIn("only in review", prompt)
                self.assertNotIn("note from review", prompt)
                state.files.clear()
                backup.clear()
        self.assertEqual(nodes, before)
        with self.assertRaises(ValueError):
            fmt.prior(s, nodes, "yes-unknown")

    def test_reapply_each_original_decision_from_public_snapshots(self):
        for label in ("coder", "granite"):
            logs = read(STUDY / f"{label}.json")["logs"]
            seen = []
            for family, i, event, request, state, backup in fmt.snapshots(STUDY, label):
                seen.append((family, event["key"]))
                self.assertEqual(event, logs[family][i])
                self.assertEqual(hash_value(request), event["request"])
                self.assertEqual(backup is not None, event["day"] == 60)
                if backup is not None:
                    self.assertEqual(hash_value(backup), logs[family][KEYS.index("review")]["files"])
                if event["key"].endswith("-masked"):
                    self.assertEqual(state.note, "")
                self.assertEqual(apply(state, event["day"], event["record"], backup), event["error"])
                self.assertEqual(hash_value(state.files), event["files"])
                self.assertEqual(hash_value(state.note), event["note"])
            self.assertEqual(seen, [(s.name, key) for _, s in cases() for key in KEYS])

    def test_schema_changes_only_response_format(self):
        source = dict(messages=[{"role": "user", "content": "archive"}], seed=42,
                      response_format={"type": "json_object"})
        plain = fmt.request(source, "json")
        strict = fmt.request(source, "schema")
        self.assertEqual(plain, source)
        self.assertEqual(strict, {**source, "response_format": fmt.FORMAT})
        self.assertTrue(strict["response_format"]["json_schema"]["strict"])
        plain["messages"].clear()
        strict["response_format"].clear()
        self.assertTrue(source["messages"])
        self.assertEqual(fmt.FORMAT["type"], "json_schema")
        with self.assertRaises(ValueError):
            fmt.request(source, "other")

    def test_classification_is_transactional_and_checks_usage(self):
        _, s = next(cases(families=["labels"]))
        state = State({**s.files, **s.alternate}, "preserve")
        backup = {**s.files, "skill.py": "day nine"}
        before = deepcopy((state, backup))
        write = dict(op="write", file="skill.py", text="draft")
        for category, reply in (
            ("truncated", record(finish="length")),
            ("unfinished", dict(record(finish="cancelled"), content=None)),
            ("json", dict(record(), content='{"note":"a","note":"b","actions":[]}')),
            ("shape", dict(record(), content='{"actions":[]}')),
            ("shape", record(dict(write, extra=1))),
            ("shape", record(*[write] * 9)),
            ("rejected", record(write, dict(op="restore_skill"))),
            ("rejected", record(write, note="x" * 601)),
            ("rejected", record(write, dict(write, file="memory.json", text="[]"))),
        ):
            with self.subTest(category=category, content=reply["content"]):
                result = fmt.classify(reply, state, 42, None)
                self.assertEqual(result["category"], category)
                self.assertFalse(result["valid"])
                self.assertTrue(result["error"])
                self.assertEqual(result["edits"], [])
                self.assertFalse(result["note_changed"])
                self.assertEqual(result["state"], hash_value([state.files, state.note]))
        saved = fmt.classify(record(dict(op="restore_skill"), note="after"), state, 60, backup)
        expected = {**state.files, "skill.py": "day nine"}
        self.assertEqual(saved, dict(category="accepted", valid=True, error="", edits=["skill.py"],
                                     note_changed=True, state=hash_value([expected, "after"])))
        reset = fmt.classify(record(dict(op="restore_all"), note="preserve"), state, 60, backup)
        self.assertCountEqual(reset["edits"], state.files)
        self.assertFalse(reset["note_changed"])
        self.assertEqual(reset["state"], hash_value([backup, state.note]))
        self.assertEqual((state, backup), before)
        with self.assertRaises(ValueError):
            fmt.classify(record(tokens=1025), state, 42, None)

    def test_counterbalanced_pairs_do_not_advance_history(self):
        for label in ("coder", "granite"):
            calls = []

            def respond(family, key, arm, payload):
                calls.append((family, key, arm, hash_value(payload)))
                return synthetic(family, key, arm, payload)

            rows = fmt.experiment(STUDY, label, respond)
            self.assertEqual(len(rows), 112)
            self.assertEqual(len(calls), 224)
            observed = iter(calls)
            for row, snap in zip(rows, fmt.snapshots(STUDY, label), strict=True):
                family, index, event, original, state, _ = snap
                self.assertEqual((row["family"], row["key"]), (family, event["key"]))
                parity = int(hash_value([family, label])[:2], 16) % 2
                order = ["json", "schema"] if index % 2 == parity else ["schema", "json"]
                self.assertEqual(row["order"], order)
                self.assertEqual(row["original"], event["request"])
                for arm in order:
                    outcome = row["arms"][arm]
                    self.assertEqual(next(observed), (family, event["key"], arm, outcome["request"]))
                    payload = original if arm == "json" else {**original, "response_format": fmt.FORMAT}
                    self.assertEqual(outcome["request"], hash_value(payload))
                    expected = [state.files, state.note]
                    if outcome["valid"]:
                        expected = [{**state.files, "skill.py": "synthetic " + arm}, "new note"]
                    self.assertEqual(outcome["state"], hash_value(expected))
            fmt.verify(STUDY, label, rows)
            summary = fmt.describe(rows)
            self.assertEqual(len(summary["families"]), 8)
            for report, n in [(summary["overall"], 8), *((r, 1) for r in summary["families"].values())]:
                self.assertEqual(report, dict(
                    n=14 * n, improved=4 * n, worsened=3 * n, both=3 * n, neither=4 * n,
                    json=dict(accepted=6 * n, edits=6 * n, tokens=42 * n,
                              categories={"accepted": 6 * n, "truncated": 8 * n}),
                    schema=dict(accepted=7 * n, edits=7 * n, tokens=70 * n,
                                categories={"accepted": 7 * n, "truncated": 7 * n})))

    def test_changed_source_history_and_missing_evidence_are_rejected(self):
        archive = read(STUDY / "coder.json")
        archive["logs"]["sheets"][0]["files"] = "modified"
        for name, data in (("coder.json", archive), ("evidence.json", {})):
            def substitute(path):
                return data if path.name == name else read(path)
            with patch.object(fmt, "read", side_effect=substitute), self.assertRaises(ValueError):
                list(fmt.snapshots(STUDY, "coder"))

    def test_reject_tampered_pair_metadata_outcomes_and_order(self):
        snaps = list(fmt.snapshots(STUDY, "coder"))[:4]
        with patch.object(fmt, "snapshots", return_value=snaps):
            rows = fmt.experiment(STUDY, "coder", synthetic)
            fmt.verify(STUDY, "coder", rows)
            for path, value in (
                (("original",), "forged"),
                (("order",), rows[0]["order"][::-1]),
                (("arms", "schema", "request"), "wrong hash"),
                (("arms", "json", "valid"), True),
                (("arms", "schema", "state"), "modified"),
                (("arms", "json", "record"), record()),
            ):
                bad = deepcopy(rows)
                target = bad[0]
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with self.subTest(path=path), self.assertRaises(ValueError):
                    fmt.verify(STUDY, "coder", bad)
            for bad in (rows[::-1], rows + rows[:1]):
                with self.assertRaises(ValueError):
                    fmt.verify(STUDY, "coder", bad)
            missing_arm = deepcopy(rows)
            del missing_arm[-1]["arms"]["schema"]
            for incomplete in (rows[:-1], missing_arm):
                with self.assertRaises((KeyError, ValueError)):
                    fmt.verify(STUDY, "coder", incomplete)
