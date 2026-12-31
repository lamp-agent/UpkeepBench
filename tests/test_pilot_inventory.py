"""Check panel coverage and identity routing without running a model or a full service replay."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import pilot_inventory as inventory


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf8")


def read(path):
    return json.loads(path.read_bytes())


@contextmanager
def small_replays():
    # Stand in for each expensive replay only. The inventory still has to find
    # every input, match the saved summaries and enforce the assigned model.
    with (
        patch.object(
            inventory.audit_invoices, "read", side_effect=lambda path: (read(path / "nanobot.json"), {})
        ),
        patch.object(inventory.results, "verify", side_effect=lambda path: read(path / "all.json")),
        patch.object(
            inventory.joint, "inspect", side_effect=lambda doc: {"episodes": doc["design"]["cases"]}
        ),
    ):
        yield


class PilotInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assigned = inventory.weights()

    def setUp(self):
        staging = tempfile.TemporaryDirectory()
        self.addCleanup(staging.cleanup)
        self.root = Path(staging.name)

    def cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            rc = inventory.main(["--root", str(self.root), *args])
        return rc, stdout.getvalue(), stderr.getvalue()

    def stage_model(self, name, *, weights=None):
        identity = {"weights_sha256": weights or self.assigned[name], "server": "fixture"}
        native = self.root / "native-v0.15" / name
        matched = {
            "provider": {"name": "local", **identity},
            "paths": dict.fromkeys(range(4), False),
            "runner_evidence": dict.fromkeys(
                ("nanobot", "agents_sdk", "openclaw", "hermes"), "fixture"
            ),
        }
        for runner in matched["runner_evidence"]:
            write(native / f"{runner}.json", matched if runner == "nanobot" else {})
        write(native / "match.json", {"local": matched})
        autonomy = self.root / "autonomy-v0.16" / name
        runs = {
            key: {
                "identity": {**identity, "device": "cpu"},
                "by_cue": {
                    cue: {"episodes": 168 if key == "all" else 42}
                    for cue in ("ordinary", "signal", "explicit")
                },
            }
            for key in ("all", "repeat", "reverse", "rotate")
        }
        summary = {"runs": runs, "matched": {"repeat": {"same_backend": True}}}
        for key in runs:
            write(autonomy / f"{key}.json", summary if key == "all" else {})
        write(autonomy / "summary.json", summary)
        write(
            self.root / "joint-v0.20" / f"{name}.json",
            {
                "identity": {**identity, "device": "cpu"},
                "design": inventory.joint.plan(),
            },
        )

    def test_empty_root_is_never_complete(self):
        rc, out, err = self.cli()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("Verified 0/9", out)
        self.assertNotIn("complete", out)
        for label in inventory.PANELS:
            self.assertIn(f"{label}  missing", out)
        rc, _, err = self.cli("--require", "qwen", "large/joint", "--require", "granite/native")
        self.assertEqual(rc, 1)
        for key in ("qwen/native", "qwen/autonomy", "qwen/joint", "large/joint", "granite/native"):
            self.assertIn(key, err)
        with self.assertRaises(SystemExit) as error:
            self.cli("--require", "qwen/unknown")
        self.assertEqual(error.exception.code, 2)

    def test_complete_and_selected_suites(self):
        with small_replays():
            self.stage_model("qwen")
            rc, out, _ = self.cli("--require", "qwen")
            self.assertEqual(rc, 0)
            self.assertIn("Verified 3/9", out)
            self.assertNotIn("complete", out)
            self.stage_model("granite")
            self.stage_model("large")
            rc, out, _ = self.cli()
            self.assertEqual(rc, 0)
            self.assertIn("Verified 9/9", out)
            self.assertIn("complete", out)

    def test_partial_groups_and_verified_weekly_subsets_remain_missing(self):
        self.stage_model("qwen")
        (self.root / "native-v0.15/qwen/match.json").unlink()
        (self.root / "autonomy-v0.16/qwen/rotate.json").unlink()
        path = self.root / "joint-v0.20/qwen.json"
        write(path, {**read(path), "design": inventory.joint.plan(["clean"])})
        with small_replays():
            rc, out, _ = self.cli("--require", "qwen")
        self.assertEqual(rc, 1)
        self.assertIn("qwen/native  missing  match.json", out)
        self.assertIn("qwen/autonomy  missing  rotate.json", out)
        self.assertIn("qwen/joint  missing  only 1/13", out)
        self.assertIn("Verified 0/9", out)

    def test_one_required_panel_with_a_backend_change(self):
        self.stage_model("granite")
        (self.root / "joint-v0.20/granite.json").unlink()
        main = self.root / "autonomy-v0.16/granite/all.json"
        verified = read(main)
        verified["matched"]["repeat"]["same_backend"] = False
        verified["runs"]["repeat"]["identity"]["device"] = "cuda"
        write(main, verified)
        write(main.with_name("summary.json"), verified)
        with small_replays():
            rc, out, _ = self.cli("--require", "granite/autonomy")
        self.assertEqual(rc, 0)
        self.assertIn("repeat backend changed", out)
        self.assertIn("granite/joint  missing", out)
        self.assertNotIn("complete", out)

    def test_wrong_weights_are_rejected_even_for_optional_panels(self):
        self.stage_model("qwen")
        self.stage_model("granite", weights=self.assigned["large"])
        with small_replays():
            rc, out, _ = self.cli("--require", "qwen")
        self.assertEqual(rc, 2)
        self.assertEqual(out.count("recorded weights SHA-256"), 3)
        self.assertIn("Verified 3/9", out)

    def test_scripted_native_control_and_a_single_wrong_repeat_are_rejected(self):
        self.stage_model("qwen")
        native = self.root / "native-v0.15/qwen/nanobot.json"
        write(native, {**read(native), "provider": {"name": "scripted"}})
        main = self.root / "autonomy-v0.16/qwen/all.json"
        data = read(main)
        data["runs"]["repeat"]["identity"]["weights_sha256"] = self.assigned["granite"]
        write(main, data)
        with small_replays():
            rc, out, _ = self.cli()
        self.assertEqual(rc, 2)
        self.assertIn("scripted control", out)
        self.assertIn("qwen/autonomy  invalid", out)
        self.assertIn("qwen/joint  verified", out)

    def test_replayed_summaries_must_match_saved_json_exactly(self):
        self.stage_model("qwen")
        match = self.root / "native-v0.15/qwen/match.json"
        write(match, read(match)["local"])
        summary = self.root / "autonomy-v0.16/qwen/summary.json"
        data = read(summary)
        data["matched"]["repeat"]["same_backend"] = 1
        write(summary, data)
        with small_replays():
            rc, out, _ = self.cli()
        self.assertEqual(rc, 2)
        self.assertIn("match.json differs", out)
        self.assertIn("summary.json differs", out)

    def test_real_verifiers_reject_unreplayable_files(self):
        self.stage_model("qwen")
        rc, out, _ = self.cli()
        self.assertEqual(rc, 2)
        for study in ("native", "autonomy", "joint"):
            self.assertIn(f"qwen/{study}  invalid", out)

    def test_frozen_designs_are_independent_of_staged_data(self):
        for folder, _ in inventory.DESIGNS.values():
            target = self.root / folder / "DESIGN.md"
            target.parent.mkdir()
            text = (inventory.STUDIES / folder / "DESIGN.md").read_text(encoding="utf8")
            target.write_bytes(text.replace("\n", "\r\n").encode("utf8"))
        self.assertEqual(inventory.weights(self.root), self.assigned)
        path = self.root / "joint-v0.20/DESIGN.md"
        path.write_text("different panel", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "frozen design"):
            inventory.weights(self.root)
