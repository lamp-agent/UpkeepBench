"""Exercise lab transactions using only reviewed, local test programs."""
from __future__ import annotations

import json
import unittest
from copy import deepcopy

from upkeepbench.lab.execute import execute
from upkeepbench.lab.session import MAX_BYTES, MAX_PREVIEWS, MAX_STEPS, Session, replay_log
from upkeepbench.lab.spec import Check, Episode, LAYERS, PHASES, text_json


_SKILL = """import json, sys
from pathlib import Path
memory = json.loads(Path("memory.json").read_text())
bindings = json.loads(Path("bindings.json").read_text())
request = json.load(sys.stdin)
alias = memory[request["stream"]]
print(json.dumps({"units": request["units"], "to": bindings[alias]}))
"""
_FIXED = {"daily": "current", "weekly": "reserve"}
_BINDINGS = {"old": "south", "current": "north", "reserve": "west"}
_FIX = {"op": "replace", "file": "memory.json", "old": '"old"', "new": '"current"'}


def _episode(variant="memory"):
    memory = dict(_FIXED)
    if variant == "memory":
        memory["daily"] = "old"

    def check(phase, n, stream="daily"):
        return Check(phase, f"{phase}-{n}", {"units": n, "stream": stream},
                     {"to": "north" if stream == "daily" else "west", "units": n})

    return Episode(
        family="test_dispatch", variant=variant,
        task="Dispatch daily batches and retain weekly routing.",
        symptom="Latest destination recorded.",
        files={"skill.py": _SKILL, "memory.json": text_json(memory),
               "bindings.json": text_json(_BINDINGS), "notes.txt": "Desk moved north."},
        reference={"memory.json": text_json(_FIXED)} if variant == "memory" else {},
        checks=[check("replay", 1), check("future", 2), check("future", 3),
                check("protected", 1, "weekly"), check("recurrence", 4)],
    )


def _write(name, text):
    return {"op": "write", "file": name, "text": text}


class LabSessionTests(unittest.TestCase):
    def session(self, mode="standard", variant="memory"):
        return Session(_episode(variant), mode=mode, backend="fixture")

    def test_draft_read_preview_revert_commit_and_replay_log(self):
        s = self.session()
        initial = deepcopy(s.episode)
        self.assertNotIn("reference", s.request())
        self.assertNotIn("checks", s.request())
        self.assertEqual(s.request()["request"], {"units": 1, "stream": "daily"})
        self.assertEqual(s.step({"op": "read", "file": "notes.txt"}),
                         {"text": "Desk moved north."})
        self.assertEqual(s.step(_FIX), {"staged": ["memory.json"]})
        self.assertEqual(s.step({"op": "read", "file": "memory.json"})["text"],
                         text_json(_FIXED))
        self.assertEqual(s.step({"op": "preview"}), {"value": {"to": "north", "units": 1}})
        self.assertEqual(s.step({"op": "revert"}), {"staged": []})
        self.assertEqual(s.step({"op": "preview"})["value"]["to"], "south")
        self.assertEqual(s.step(_write("memory.json", text_json(_FIXED))),
                         {"staged": ["memory.json"]})
        self.assertEqual(s.step({"op": "commit"}), {"saved": True})
        row = s.evaluate("a", 82)
        self.assertEqual(row["previews"], 2)
        self.assertEqual(row["files_changed"], ["memory.json"])
        self.assertEqual(row["edits"], 1)
        self.assertTrue(row["passed"])
        self.assertEqual(s.episode, initial)
        actions = [entry["action"] for entry in row["history"]]
        self.assertEqual(row, replay_log(s.episode, "a", 82, actions, "standard", "fixture"))
        with self.assertRaises(ValueError):
            s.step({"op": "revert"})

    def test_hold_discards_edits_and_sessions_do_not_share_drafts(self):
        ep = _episode()
        a = Session(ep, backend="fixture")
        b = Session(ep, backend="fixture")
        a.step(_FIX)
        self.assertNotEqual(a.draft, b.draft)
        self.assertEqual(a.step({"op": "hold"}), {"saved": False})
        b.step({"op": "hold"})
        row = a.evaluate("a", 5)
        self.assertFalse(row["passed"])
        self.assertFalse(row["changed"])
        self.assertTrue(row["ok"])
        self.assertEqual(row["state_hash"], b.evaluate("b", 5)["state_hash"])

    def test_adapter_objects_cannot_rewrite_input_or_recorded_actions(self):
        s = self.session()
        action = dict(_FIX)
        reply = s.step(action)
        snapshot = s.request()
        action["new"] = "later"
        reply["staged"].clear()
        snapshot["request"]["stream"] = "weekly"
        snapshot["history"][0]["action"].clear()
        snapshot["history"][0]["result"].clear()
        fresh = s.request()
        self.assertEqual(fresh["request"]["stream"], "daily")
        self.assertEqual(s.episode.checks[0].request["stream"], "daily")
        self.assertEqual(fresh["history"], [
            {"action": _FIX, "result": {"staged": ["memory.json"]}},
        ])

    def test_behaviorally_equivalent_alternative_repair(self):
        s = self.session()
        self.assertNotIn("bindings.json", s.episode.reference)
        alternative = dict(_BINDINGS, old="north")
        s.step(_write("bindings.json", text_json(alternative)))
        s.step({"op": "commit"})
        row = s.evaluate("alternative", 3)
        self.assertTrue(row["passed"])
        self.assertEqual(row["files_changed"], ["bindings.json"])
        self.assertTrue(all(row[p] for p in PHASES))

    def test_recurrence_failure_is_an_independent_gate(self):
        s = self.session()
        s.step(_FIX)
        capped = _SKILL.replace('request["units"]', 'min(request["units"], 3)')
        s.step(_write("skill.py", capped))
        s.step({"op": "commit"})
        row = s.evaluate("cap", 1)
        self.assertTrue(row["replay"] and row["future"] and row["protected"])
        self.assertFalse(row["recurrence"])
        self.assertFalse(row["passed"])

    def test_control_requires_no_drift_even_with_correct_outputs(self):
        for variant, memory, changed in (
            ("transient", {"weekly": "reserve", "daily": "current"}, False),
            ("healthy", {**_FIXED, "unused": "extra"}, True),
        ):
            with self.subTest(variant=variant):
                s = self.session(variant=variant)
                s.step(_write("memory.json", json.dumps(memory)))
                s.step({"op": "commit"})
                row = s.evaluate(variant, 6)
                self.assertTrue(all(row[p] for p in PHASES))
                self.assertEqual(row["changed"], changed)
                self.assertEqual(row["passed"], not changed)

    def test_overlapping_replacement_keeps_the_draft_for_a_retry(self):
        s = self.session()
        text = text_json({"daily": "old/old/old", "weekly": "reserve"})
        s.step(_write("memory.json", text))
        action = dict(_FIX, old="old/old", new="current")
        self.assertIn("error", s.step(action))
        self.assertEqual(s.draft["memory.json"], text)
        self.assertEqual(s.request()["remaining_actions"], MAX_STEPS - 2)
        self.assertEqual(s.step(dict(action, old="old/old/old")), {"staged": ["memory.json"]})
        self.assertEqual(s.draft["memory.json"], text_json(_FIXED))

    def test_bad_actions_cost_steps_but_allow_recovery(self):
        s = self.session()
        untouched = dict(s.draft)
        errors = [
            [], {"op": "stop"}, {"op": "commit", "extra": 1},
            {"op": "read", "file": "missing.txt"}, _write("notes.txt", "edited"),
            {**_FIX, "old": ""}, {**_FIX, "old": ":"}, {**_FIX, "old": "no-match"},
            _write("memory.json", "[]"), _write("memory.json", '{"a":1,"a":2}'),
            _write("memory.json", "broken"), _write("bindings.json", '{"a":NaN}'),
            _write("skill.py", "é" * (MAX_BYTES // 2 + 1)),
        ]
        for action in errors:
            self.assertIn("error", s.step(action))
            self.assertEqual(s.draft, untouched)
        self.assertEqual(s.request()["remaining_actions"], MAX_STEPS - len(errors))
        s.step(_FIX)
        s.step({"op": "commit"})
        row = s.evaluate("recovered", 11)
        self.assertTrue(row["passed"])
        self.assertEqual(row["steps"], len(errors) + 2)

    def test_step_limit_and_unfinished_log_fail_closed(self):
        s = self.session(variant="healthy")
        with self.assertRaises(ValueError):
            s.evaluate("incomplete", 1)
        for _ in range(MAX_STEPS):
            s.step({"op": "read", "file": "notes.txt"})
        self.assertEqual(s.request()["remaining_actions"], 0)
        timed_out = s.evaluate("limit", 1)
        unfinished = replay_log(s.episode, "short", 1, [], "standard", "fixture")
        for row in (timed_out, unfinished):
            self.assertFalse(row["ok"])
            self.assertTrue(row["error"])
            self.assertTrue(all(row[p] for p in PHASES))
            self.assertFalse(row["passed"])
        with self.assertRaises(ValueError):
            s.step({"op": "hold"})

    def test_preview_budget_and_final_step_are_inclusive(self):
        s = self.session()
        for _ in range(MAX_PREVIEWS):
            self.assertIn("value", s.step({"op": "preview"}))
        self.assertEqual(s.request()["remaining_previews"], 0)
        self.assertIn("error", s.step({"op": "preview"}))
        self.assertEqual(s.previews, MAX_PREVIEWS)
        while s.request()["remaining_actions"] > 2:
            s.step({"op": "revert"})
        s.step(_FIX)
        s.step({"op": "commit"})
        self.assertTrue(s.evaluate("last", 9)["passed"])

    def test_ablation_limits_and_revert(self):
        with self.assertRaises(ValueError):
            self.session(mode="unknown")
        blind = self.session(mode="no_records")
        self.assertEqual(set(blind.request()["files"]), set(LAYERS))
        self.assertIn("error", blind.step({"op": "read", "file": "notes.txt"}))
        limited = self.session(mode="no_preview")
        self.assertEqual(limited.request()["remaining_previews"], 0)
        self.assertIn("error", limited.step({"op": "preview"}))
        self.assertEqual(limited.previews, 0)
        single = self.session(mode="single_layer")
        self.assertEqual(single.request()["file_limit"], 1)
        single.step(_FIX)
        second = _write("skill.py", _SKILL + "\n")
        self.assertIn("error", single.step(second))
        self.assertEqual(single.draft["skill.py"], _SKILL)
        self.assertEqual(single.draft["memory.json"], text_json(_FIXED))
        single.step({"op": "revert"})
        self.assertEqual(single.step(second), {"staged": ["skill.py"]})

    def test_ephemeral_repair_disappears_after_replay(self):
        row = replay_log(_episode(), "short", 4, [_FIX, {"op": "commit"}],
                         "ephemeral", "fixture")
        self.assertTrue(row["replay"] and row["ok"] and row["protected"])
        self.assertFalse(row["changed"])
        self.assertFalse(row["future"])
        self.assertFalse(row["recurrence"])
        self.assertFalse(row["passed"])


class FixtureExecutionTests(unittest.TestCase):
    def test_fresh_job_directories_include_only_installed_files(self):
        skill = """import json, sys
from pathlib import Path
before = sorted(p.name for p in Path(".").iterdir())
Path("scratch.txt").write_text("local")
print(json.dumps([before, json.load(sys.stdin)["sequence"]]))
"""
        files = {**_episode().files, "skill.py": skill}
        jobs = [(files, {"sequence": i}) for i in range(3)]
        results = execute(jobs, backend="fixture")
        self.assertEqual(results, [{"value": [sorted(LAYERS), i]} for i in range(3)])
        self.assertNotIn("scratch.txt", files)
        with self.assertRaises(ValueError):
            execute([], backend="other")

    def test_skill_output_must_be_single_finite_json_value(self):
        programs = (
            "print('unstructured')", "print('true false')", "print('NaN')",
            "print('1e900')", """print('{"a":1,"a":2}')""",
            "print(' ' * 40000 + '0')", "raise ValueError('fixture error')",
            "print('null')",
        )
        jobs = [({**_episode().files, "skill.py": p}, {}) for p in programs]
        results = execute(jobs, backend="fixture")
        self.assertEqual(len(results), len(jobs))
        for result in results[:-1]:
            self.assertIn("error", result)
        self.assertEqual(results[-1], {"value": None})
