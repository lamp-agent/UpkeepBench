"""Invariants of the versioned, shared-prefix maintenance protocol."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from upkeepbench.field.engine import State, trajectory, transact, replay
from upkeepbench.field.grade import grade, grade_one, probes
from upkeepbench.field.intervene import intervene
from upkeepbench.field.offline import form
from upkeepbench.field.panel import load, manifest, unpack
from upkeepbench.field.stats import summarize
from upkeepbench.field.analysis import retention
from upkeepbench.lab.experiment import save


def hold(obs):
    return {"actions": [], "note": obs["note"]}


class FieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = load(42)
        cls.s = cls.panel[0]

    def test_overlapping_replace_rolls_back_all_staged_edits(self):
        state = State(dict(self.s.files), note="original")
        original = deepcopy(state)
        install = {"op": "write", "file": "memory.json", "text": '{"route":"abcabcabc"}'}
        patch = {"op": "replace", "file": "memory.json", "old": "abcabc", "new": "right"}
        edit = {"actions": [install, patch], "note": "changed"}
        self.assertIn("match once", transact(state, 7, edit, "standard"))
        self.assertEqual(state, original)
        patch["old"] = "abcabcabc"
        self.assertFalse(transact(state, 7, edit, "standard"))
        self.assertEqual(json.loads(state.files["memory.json"]), {"route": "right"})
        self.assertEqual(state.vault[7], state.files)
        self.assertEqual(state.note, "changed")

    def test_panel_roundtrip_and_identity(self):
        self.assertEqual(self.panel, [unpack(asdict(s)) for s in self.panel])
        self.assertEqual(manifest(self.panel)["distinct_probes"], 62)
        self.assertNotEqual(manifest(self.panel), manifest(load(43)))
        self.assertEqual(manifest(self.panel)["panel_sha256"],
                         "2db948caf9c56fc4118a02fc05339d1506b1ba6567e1897fa4bc9094b349f50a")
        with TemporaryDirectory() as tmp:
            data = Path(tmp) / "service.json"
            save(data, asdict(self.s))
            self.assertEqual(load(0, [data]), [self.s])
            with self.assertRaises(ValueError):
                load(0, [data, data])

    def test_common_ancestors_no_future_information(self):
        seen = []

        def answer(obs):
            seen.append(deepcopy(obs))
            obs["files"].clear()
            if obs["sample_request"] is not None:
                obs["sample_request"].clear()
            return hold(obs)
        tree = trajectory(self.s, agent=answer)
        self.assertEqual(len(tree["events"]), 14)
        self.assertEqual([o["day"] for o in seen], [7, 14, 21, 35, 50, 50, 21, 35, 50, 50])
        self.assertEqual([o["sample_request"] is None for o in seen], [False] + [True] * 9)
        self.assertTrue(all(o["files"] == self.s.files for o in seen))
        self.assertTrue(all({"switched", "approved", "expected", "rollback", "fix", "alternate",
                             "checks"}.isdisjoint(o) for o in seen))
        self.assertNotIn(self.s.plan, json.dumps(seen[0]))
        self.assertEqual(seen[3], seen[7])  # No note left by this policy.
        self.assertNotEqual(seen[2]["notice"], seen[6]["notice"])
        self.assertEqual(seen[4], seen[5])
        self.assertEqual(tree, replay(self.s, tree["actions"], "standard"))
        d90 = {p.name for e in tree["events"].values() if e["day"] == 90
               for p in probes(self.s, e)}
        earlier = {p.name for e in tree["events"].values() if e["day"] < 90
                   for p in probes(self.s, e)}
        self.assertFalse(earlier & d90)

    def test_atomic_edit_and_state_interventions(self):
        install = {"op": "write", "file": "skill.py", "text": "print(1)"}
        state = State(dict(self.s.files))
        bad = {"op": "replace", "file": "skill.py", "old": "unmatched", "new": "x"}
        for actions in [[install, bad], [install] * 9, [dict(install, file="logs")],
                        [dict(install, file="memory.json", text='{"a":1,"a":2}')],
                        [dict(install, file="memory.json", text='{"a":1e999}')],
                        [{"op": "restore", "day": 90}]]:
            self.assertTrue(transact(state, 7, {"actions": actions, "note": "dropped"}, "standard"))
            self.assertEqual(state, State(self.s.files))
        self.assertFalse(transact(state, 7, {"actions": [install], "note": "a"}, "no_notes"))
        self.assertEqual(state.note, "")
        state.files["skill.py"] = self.s.files["skill.py"]
        self.assertFalse(transact(state, 14, {"actions": [{"op": "restore", "day": 7}],
                                              "note": "b"}, "standard"))
        self.assertEqual(state.files["skill.py"], "print(1)")
        empty = State(self.s.files)
        self.assertFalse(transact(empty, 7, {"actions": [install], "note": "b"}, "no_snapshots"))
        self.assertEqual(empty.vault, {})

    def test_reference_and_counterfactuals(self):
        s = self.s
        tree = trajectory(s, policy="reference")
        rows, _ = grade_one(s, tree, "fixture")
        stats = summarize(rows)
        self.assertEqual(stats["primary"], 1)
        self.assertEqual(stats["metrics"]["d50_induced_rescue"]["count"], 2)
        original = {"actions": {s.name: tree["actions"]}, "manifest": manifest([s]),
                    "mode": "standard", "label": "authored"}
        new = intervene([s], original, "hold")
        disabled = replay(s, new["actions"][s.name], "standard")
        for node, event in tree["events"].items():
            if event["day"] < 50:
                self.assertEqual(disabled["events"][node], event)
        disabled_rows = grade_one(s, disabled, "fixture")[0]
        # The final bikes feed is correctly empty even with the old script.
        # Do not equate an unattended pass with retained functioning.
        self.assertEqual(summarize(disabled_rows)["metrics"]["d90_pass"]["count"], 4)
        self.assertEqual(retention(disabled_rows)["all"]["both"], 2)
        self.assertEqual(retention(disabled_rows)["rollback"]["future_only"], 2)
        restored = intervene([s], original, "latest")
        new_tree = replay(s, restored["actions"][s.name], "standard")
        self.assertEqual(set(tree["states"]), set(new_tree["states"]))

    def test_roundtrip_forms_and_invalid_logs(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i in range(10):
                packet = form([self.s], folder, i)
                save(folder / f"packet-{i}.json", packet)
                save(folder / f"answers-{i}.json", {k: hold(o) for k, o in packet.items()})
            log = form([self.s], folder, 10)
            self.assertEqual(log["actions"][self.s.name], trajectory(self.s, agent=hold)["actions"])
            with patch("upkeepbench.field.grade.execute",
                       side_effect=lambda jobs, backend: [{"value": None}] * len(jobs)) as run:
                grade([self.s], log=log)
                self.assertTrue(all(x.args[1] == "docker" for x in run.call_args_list))
            with self.assertRaises(ValueError):
                grade(self.panel, log=log)
            log["actions"][self.s.name][1]["observation_sha256"] = "changed"
            with self.assertRaises(ValueError):
                grade([self.s], log=log)
            (folder / "packet-0.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                form([self.s], folder, 10)
