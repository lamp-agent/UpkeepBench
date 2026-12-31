"""Test the public evidence index without network access or component execution."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

from upkeepbench import casebook
from upkeepbench.casebook import events
from upkeepbench.casebook.__main__ import main
from upkeepbench.lab.catalog import hash_value


@lru_cache(maxsize=16)
def _read(path):
    return json.loads(Path(path).read_bytes())


def _resolve(ref):
    path, fragment = ref.split("#/")
    item = _read(path)
    for key in fragment.split("/"):
        key = key.replace("~1", "/").replace("~0", "~")
        item = item[int(key) if isinstance(item, list) else key]
    return item


class CasebookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (
            patch("subprocess.Popen", side_effect=AssertionError("unexpected process")),
            patch("socket.create_connection", side_effect=AssertionError("unexpected network call")),
        ):
            cls.doc = casebook.audit()
        cls.events = cls.doc["component_changes"]
        cls.counts = cls.doc["counts"]["component_changes"]

    @classmethod
    def tearDownClass(cls):
        _read.cache_clear()

    def test_history_is_bijective_and_paired(self):
        seen = set()
        table = (casebook.INDEX.parent / "README.md").read_text(encoding="utf8")
        for name, event in self.events.items():
            inputs = list(event["conditions"].values())
            faults = sum(r["kind"] == "incident" for r in inputs)
            self.assertIn(f"[{name}]({event['source']}) | {faults} | {len(inputs) - faults} |", table)
            self.assertTrue(event["reproduced"])
            self.assertTrue(Path(event["probe"]).is_file())
            self.assertEqual(set(_resolve(event["source_files"])), {"before", "after"})
            if event["adapter"]:
                self.assertIn(name, _resolve(event["adapter"])["for"])
            for key, row in event["conditions"].items():
                case = _resolve(row["specification"])
                self.assertEqual((case["id"], hash_value(case["input"])), (key, row["input_digest"]))
                for side, ref in row["observations"].items():
                    raw = _resolve(ref.rsplit("/", 1)[0])
                    self.assertEqual((raw["incident"], raw["condition"], raw["side"]), (name, key, side))
                    expected = dict(case["expected"])
                    if side == "before":
                        expected.update(case.get("symptom", {}))
                    self.assertEqual(_resolve(ref), expected)
                    self.assertNotIn(ref, seen)
                    seen.add(ref)
        self.assertEqual((len(self.events), self.counts["projects"], len(seen)), (15, 6, 82))
        self.assertEqual((self.counts["fault_inputs"], self.counts["control_inputs"]), (17, 24))
        self.assertEqual(events.summarize(_read(casebook.INDEX)["component_changes"]), self.counts)

    def test_later_evidence_preserves_both_gaps_and_repeats(self):
        filled = set()
        repeats = set()
        for name, event in self.events.items():
            for key, row in event["conditions"].items():
                for attempt in row["snapshot"].values():
                    self.assertTrue(_resolve(attempt["record"]))
                supplemental = row["supplement"]
                if not supplemental:
                    continue
                self.assertTrue(_resolve(supplemental["record"]))
                group = "hermes" if name.startswith("hermes-") else "openclaw"
                manifest = _read(self.doc["receipts"][group]["source_lock"])
                self.assertEqual(event["repo"], manifest["repo"])
                self.assertEqual(event["later"]["commit"], manifest["revision"])
                if supplemental["overlap"] == "repeat":
                    self.assertEqual(row["snapshot"]["adapted"]["status"], "healthy")
                    repeats.add((name, key))
                else:
                    self.assertEqual(row["snapshot"]["direct"]["status"], "incomplete")
                    filled.add((name, key))
        self.assertEqual((len(filled), len(repeats)), (10, 5))
        self.assertEqual(
            self.counts["snapshot_inputs"], {"healthy": 30, "historical": 1, "incomplete": 10}
        )
        self.assertEqual(self.counts["inputs_with_later_evidence"], 41)
        self.assertEqual(self.counts["new_independent_changes_from_supplements"], 0)
        reset = self.events["mem0-reset"]
        self.assertEqual(
            reset["conditions"]["same-manager"]["snapshot"]["direct"]["status"], "historical"
        )
        self.assertIsNone(reset["context"]["current_public_client_regression"])
        self.assertTrue(self.events["memu-skills"]["direct_files_equal_to_fix"])

    def test_projection_or_historical_mismatch_rejected(self):
        case = {"id": "x", "expected": {"saved": True}, "symptom": {"saved": False}}
        ledger = {
            ("a", "x", side): (i, {"saved": bool(i)}) for i, side in enumerate(("before", "after"))
        }
        snapshot = {"direct": {"x": {"status": "incomplete"}}}
        extra = {("a", "x"): ({"saved": 1}, "changed", "shared_fields")}
        with self.assertRaisesRegex(ValueError, "projected fields"):
            events._condition("a", 0, case, ledger, snapshot, extra)
        ledger["a", "x", "before"] = (0, {"saved": True})
        with self.assertRaisesRegex(ValueError, "historical evidence"):
            events._condition("a", 0, case, ledger, snapshot, {})

    def test_release_and_format_counts_have_different_units(self):
        packages = self.doc["package_version_pairs"]
        self.assertEqual(len(packages), 12)
        for key, total in (("rounds_requests", 2336), ("relay_requests", 4178)):
            self.assertEqual(sum(sum(r.get(key, [])) for r in packages.values()), total)
        for row in packages.values():
            self.assertIsNone(row["upstream_commit"])
            self.assertEqual(len(row["versions"]), 2)
            self.assertTrue(row["urls"])
        formats = self.doc["standards_based_fixtures"]
        self.assertEqual(set(formats), {"bikes", "books", "notebooks", "reading"})
        self.assertTrue(all("versions" not in row for row in formats.values()))
        for fixture in formats.values():
            self.assertEqual(_resolve(fixture["source"]), fixture["fixture_digest"])
        self.assertFalse(
            self.doc["evidence_types"]["standards_based_fixtures"]["upstream_application_run"]
        )

    def test_filing_exercise_is_shared_across_runners(self):
        data = self.doc["reuse"]["invoice_filing"]
        runners = data["runners"]
        self.assertEqual(runners["nanobot"]["commit"], self.events["nano-memory"]["after"]["commit"])
        self.assertEqual(runners["hermes"]["commit"], self.events["hermes-cron"]["after"]["commit"])
        self.assertNotEqual(runners["hermes"]["commit"], self.events["hermes-cron"]["later"]["commit"])
        self.assertEqual(
            runners["openclaw"]["commit"], self.events["claw-session-sync"]["later"]["commit"]
        )
        self.assertIsNone(runners["agents_sdk"]["commit"])
        for runner in runners.values():
            self.assertEqual(hash_value(_read(runner["record"])), runner["digest"])
        for name, index in data["controls"].items():
            self.assertEqual((index["openings"], len(index["paths"]), index["turns"]), (2, 4, 10))
            hermes = _read(runners["hermes"]["record"])[name]
            self.assertIsNone(hermes["replay"])
            self.assertEqual(hermes["turns"], _read(runners["nanobot"]["record"])[name]["turns"])
            for runner in ("openclaw", "agents_sdk"):
                replay = _read(runners[runner]["record"])[name]
                self.assertEqual(replay["source_digest"], index["source_digest"])
                self.assertEqual(sorted(replay["paths"]), index["paths"])

    def test_inspecting_one_case_retains_the_scope(self):
        with patch("upkeepbench.casebook.build", return_value=self.doc):
            for name, group in (
                ("sheets", "package_version_pairs"),
                ("books", "standards_based_fixtures"),
                ("mem0-reset", "component_changes"),
            ):
                with redirect_stdout(io.StringIO()) as output:
                    main(["show", name])
                row = json.loads(output.getvalue())
                self.assertEqual(row[group], self.doc[group][name])
                self.assertEqual(row["evidence_type"], self.doc["evidence_types"][group])
                self.assertFalse(row["applies_to_all_entries"]["blind_eligible"])

    def test_downstream_overlap_and_evidence_scope(self):
        reuse = self.doc["reuse"]
        self.assertEqual(reuse["watch_and_methods"]["identical_records"], 128)
        nano = reuse["nano-memory"]
        services = nano["shared_services"]
        self.assertEqual(services["speaker_batches_per_service"], {"invoices": 36, "reminders": 36})
        self.assertEqual(set(services["variation_worlds_per_arm"].values()), {432})
        self.assertEqual(services["speaker_episodes_per_controller"], 576)
        self.assertEqual(services["followup_fields_per_controller_per_repeat"], 576)
        self.assertIsNone(services["independent_source_count"])
        self.assertEqual(nano["unique_transition_keys_in_clarify_and_both_variations"], 4499)
        later = nano["storage"]["studies/memory-v0.12/variation/cross"]
        self.assertEqual(later["from_immediate_parent"], 1313)
        [overlap] = later["also_in_earlier_but_not_parent"]
        self.assertEqual(_resolve(overlap["first_record"]), _resolve(overlap["later_record"]))
        self.assertEqual(nano["impact"]["distinct_file_inventories"], 3)
        self.assertEqual(len(nano["impact"]["revisions"]), 4)
        for row in nano["impact"]["revisions"]:
            self.assertEqual(_resolve(row["record"])["origin"]["revision"], row["commit"])
        for name, key in (("environment", "inputs"), ("skills", "reference_only")):
            for event, references in reuse[name][key].items():
                for path, ref in references.items():
                    condition, side = path.split("/")
                    self.assertEqual(
                        ref, self.events[event]["conditions"][condition]["observations"][side]
                    )
        policy = self.doc["applies_to_all_entries"]
        self.assertTrue(policy["public"] and policy["used_for_development"])
        self.assertFalse(policy["blind_eligible"])
        for field in (
            "real_user_outcomes",
            "independent_review",
            "independent_replication",
            "upstream_redistribution_permission",
        ):
            self.assertIsNone(policy[field])

    def test_contradictory_observations_for_same_key_are_rejected(self):
        seen = {}
        casebook.reuse._older_matches("original", {"file": {"ok": True}}, None, seen)
        with self.assertRaisesRegex(ValueError, "conflicting evidence"):
            casebook.reuse._older_matches("extension", {"file": {"ok": 1}}, {"transitions": {}}, seen)

    def test_cli_export_check_and_change_detection(self):
        output = io.StringIO()
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("upkeepbench.casebook.build", return_value=self.doc) as rebuild,
            redirect_stdout(output),
            redirect_stderr(io.StringIO()),
        ):
            path = Path(tmp) / "index.json"
            main(["export", "--out", str(path)])
            main(["audit", "--index", str(path)])
            self.assertIn("Verified 15 public changes", output.getvalue())
            with self.assertRaises(SystemExit):
                main(["export", "--out", str(path)])
            saved = json.loads(path.read_bytes())
            self.assertEqual(saved, self.doc)
            rebuild.return_value = {}
            with self.assertRaisesRegex(ValueError, "sources and casebook"):
                casebook.audit(path)
            saved["counts"]["component_changes"]["changes"] += 1
            path.write_text(json.dumps(saved), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "published receipt"):
                casebook.audit(path)
