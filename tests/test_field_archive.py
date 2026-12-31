"""Validate the study archive as data. No model output is executed by these tests."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from scripts.reproduce_field import (
    ARCHIVE,
    FIELD,
    ROOT,
    check_module,
    check_replacements,
    check_source,
)
from upkeepbench.field.analysis import summarize_evidence
from upkeepbench.field.engine import replay
from upkeepbench.field.grade import grade
from upkeepbench.field.intervene import intervene
from upkeepbench.field.merge import experiment
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import parse


class StudyArchiveTests(TestCase):
    def test_editor_change_is_limited_to_the_reviewed_match_rule(self):
        design = parse((ARCHIVE / "design.json").read_bytes())
        digest = design["source_hashes"]["engine"]
        engine = (ROOT / "upkeepbench" / "field" / "engine.py").read_bytes()
        check_module("engine", engine, digest)
        for change in (engine + b"# different", engine.replace(b"source.rfind", b"source.find")):
            with self.assertRaisesRegex(ValueError, "frozen code"):
                check_module("engine", change, digest)
        for old in ("aba", "abab", "abcabc", "aaa", "", None):
            with self.assertRaisesRegex(ValueError, "original editor"):
                check_replacements({"reply": [{"op": "replace", "old": old}]})
        self.assertEqual(check_replacements([{"op": "replace", "old": "a"}]), 1)
        self.assertEqual(check_replacements(parse((ARCHIVE / "actions.json").read_bytes())), 9)
        merger = [parse(path.read_bytes()) for path in (ARCHIVE / "merge").glob("answers-*.json")]
        self.assertEqual(check_replacements(merger), 15)

    def test_parent_coverage_and_observation_chain(self):
        panel, log = check_source()
        results = parse((ARCHIVE / "results.json").read_bytes())["development"]["field"]
        for name in FIELD:
            trial = log if name == "pilot" else intervene(panel, log, name)
            self.assertEqual(results[name]["action_sha256"], hash_value(trial["actions"]))
            for s in panel:
                tree = replay(s, trial["actions"][s.name], trial["mode"])
                self.assertEqual(len(tree["branches"]), 4)
        for i in range(4):
            packet = experiment(panel, log, i)
            reply = parse((ARCHIVE / "merge" / f"answers-{i}.json").read_bytes())
            self.assertEqual(packet.keys(), reply.keys())

    def test_no_misleading_summary_after_outcome_tampering(self):
        panel, log = check_source()
        with patch("upkeepbench.field.grade.execute",
                   side_effect=lambda jobs, backend: [{"error": "stub"} for _ in jobs]):
            report = grade(panel, log=log)
        summarize_evidence(report, panel)
        corrupted = deepcopy(report)
        first = corrupted["rows"][0]
        current = first["windows"][0]
        item = corrupted["evidence"][first["family"]][current["post"]][current["probes"][0]]
        item["observed"] = {"value": item["expected"]}
        with self.assertRaisesRegex(ValueError, "output comparison"):
            summarize_evidence(corrupted, panel)
        item["expected"] = "wrong"
        with self.assertRaisesRegex(ValueError, "installed target"):
            summarize_evidence(corrupted, panel)
