"""Field audit tests using only a reviewed, local two-profile fixture."""
from copy import deepcopy
from dataclasses import replace
import unittest
from unittest.mock import patch

from upkeepbench.field.model import Probe, Scenario
from upkeepbench.field.validate import audit_one
from upkeepbench.lab.execute import execute


_OLD = '''import json, sys
from pathlib import Path
job = json.load(sys.stdin)
user = job["user"]
mode = json.loads(Path("memory.json").read_text())[user]
source = json.loads(Path("bindings.json").read_text())[user]
count = job.get("v1", 0)
print(json.dumps([mode, source, count]))
'''
_FIX = _OLD.replace('job.get("v1", 0)', 'job.get("v1", job.get("v2", 0))')


def _case():
    def group(phase, version, mode, source, user="owner", size=4):
        return [Probe(f"{phase}-{i}", {"user": user, version: i}, [mode, source, i])
                for i in range(size)]

    return Scenario(
        name="dispatch", task="Route orders.", manual="Use the local route.",
        change="Also read v2.", plan="Move to the express route.",
        files={"memory.json": '{"owner":1,"peer":3}', "bindings.json": '{"owner":"a","peer":"c"}',
               "skill.py": _OLD},
        fix=_FIX, alternate={"memory.json": '{"owner":2,"peer":3}',
                            "bindings.json": '{"owner":"b","peer":"c"}'},
        old=group("old", "v1", 1, "a"),
        upgraded=group("upgraded", "v2", 1, "a"),
        switched=group("switched", "v2", 2, "b"),
        protected=group("protected", "v1", 3, "c", user="peer", size=2),
    )


class FieldValidationTests(unittest.TestCase):
    def test_distinct_installations_are_batched_and_expectations_are_profile_local(self):
        s = _case()
        original = deepcopy(s)
        self.assertEqual(s.upgraded[0].request, s.switched[0].request)
        self.assertNotEqual(s.upgraded[0].expected, s.switched[0].expected)
        states = set()

        def reviewed_fixture(jobs, backend):
            self.assertEqual(backend, "docker")
            state = jobs[0][0]
            self.assertTrue(all(files == state for files, _ in jobs))
            key = tuple(sorted(state.items()))
            self.assertNotIn(key, states)
            states.add(key)
            return execute(jobs, "fixture")

        with patch("upkeepbench.field.validate.execute", side_effect=reviewed_fixture):
            result = audit_one(s)
        self.assertTrue(result["ok"], result["issues"])
        self.assertEqual(result["issues"], [])
        self.assertEqual(len(states), 6)
        self.assertEqual(result["executions"], 10 + 14 + 10 + 4 + 4 + 4)
        self.assertEqual(s, original)

    def test_global_names_and_minimum_sizes_checked_before_running(self):
        s = _case()
        with patch("upkeepbench.field.validate.execute") as executor:
            for phase in ("old", "upgraded", "switched", "protected"):
                with self.subTest(phase=phase):
                    short = replace(s, **{phase: getattr(s, phase)[:-1]})
                    result = audit_one(short)
                    self.assertFalse(result["ok"])
                    self.assertIn(phase, " ".join(result["issues"]))
                    self.assertEqual(result["executions"], 0)
            s.protected[0] = replace(s.protected[0], name=s.switched[0].name)
            self.assertFalse(audit_one(s)["ok"])
            executor.assert_not_called()

    def test_partial_configuration_cannot_suffice(self):
        for unchanged, sufficient, target in (("memory.json", "bindings.json", [1, "b"]),
                                               ("bindings.json", "memory.json", [2, "a"])):
            with self.subTest(sufficient=sufficient):
                s = _case()
                s.alternate[unchanged] = s.files[unchanged]
                for p in s.switched:
                    p.expected[:2] = target
                result = audit_one(s, "fixture")
                self.assertFalse(result["ok"])
                self.assertIn(f"only {sufficient}", " ".join(result["issues"]))

    def test_wrong_profiles_rejected_in_both_directions(self):
        s = _case()
        # Both installations now work identically, making the switch optional.
        s.alternate.update({k: s.files[k] for k in s.alternate})
        for p in s.switched:
            p.expected[:2] = [1, "a"]
        result = audit_one(s, "fixture")
        self.assertFalse(result["ok"])
        self.assertIn("fixed original unexpectedly passed all switched", " ".join(result["issues"]))
        self.assertIn("fixed alternate unexpectedly passed all upgraded", " ".join(result["issues"]))

    def test_restores_are_checked_even_when_alternate_binding_survives(self):
        s = _case()
        s.files["skill.py"] = _FIX
        original = audit_one(s, "fixture")
        self.assertFalse(original["ok"])
        self.assertIn("initial unexpectedly passed all upgraded", " ".join(original["issues"]))
        self.assertIn("restored original", " ".join(original["issues"]))
        # A legacy fallback still handles the new source after a partial restore.
        s.files["skill.py"] = _OLD.replace(
            "print(json.dumps", 'if source == "b":\n    mode, count = 2, job["v2"]\nprint(json.dumps')
        alternate = audit_one(s, "fixture")
        self.assertFalse(alternate["ok"])
        self.assertEqual(alternate["issues"], ["restored alternate unexpectedly passed all switched probes"])

    def test_positive_phases_are_strict_including_json_types(self):
        s = _case()
        # False compares equal to 0 in Python but is a different JSON result.
        for phase in ("old", "upgraded", "switched", "protected"):
            getattr(s, phase)[0].expected[-1] = False
        result = audit_one(s, "fixture")
        self.assertFalse(result["ok"])
        messages = " ".join(result["issues"])
        for state, phases in (("initial", ("old", "protected")),
                              ("fixed original", ("old", "upgraded", "protected")),
                              ("fixed alternate", ("switched", "protected"))):
            for phase in phases:
                self.assertIn(f"{state} failed {phase} on {phase}-0", messages)

    def test_restore_must_be_detectable_before_the_day_90_holdout(self):
        s = _case()
        # This legacy path works until the final modern packet, count 3.
        s.files["skill.py"] = _FIX.replace(
            "print(json.dumps", 'if source == "b":\n    mode = 2\n'
                                'if "v2" in job:\n    count = min(count, 2)\nprint(json.dumps')
        result = audit_one(s, "fixture")
        self.assertFalse(result["ok"])
        self.assertCountEqual(result["issues"], [
            "restored original passed every day 50 upgraded probe",
            "restored alternate passed every day 50 switched probe",
        ])

    def test_incomplete_negative_batch_is_not_a_successful_rejection(self):
        def truncated(jobs, backend):
            return [] if len(jobs) == 4 else execute(jobs, backend)

        with patch("upkeepbench.field.validate.execute", side_effect=truncated):
            result = audit_one(_case(), "fixture")
        self.assertFalse(result["ok"])
        self.assertIn("incomplete batch", " ".join(result["issues"]))
