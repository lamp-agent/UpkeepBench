"""Check the late acquisition separately, without starting workers or inference."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from scripts import relay_27b as later
from upkeepbench.relay import archive, engine


class LaterCollection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle, cls.manifest = later.load(later.ROOT)
        with patch(
            "upkeepbench.relay.runtime.run_pinned",
            side_effect=AssertionError("unexpected worker"),
        ):
            cls.result = later.check(cls.bundle, cls.manifest)

    def test_frozen_run_retains_the_original_coverage(self):
        self.assertNotIn("large", archive.CANDIDATES)
        self.assertIn("large", archive.UNAVAILABLE)
        self.assertEqual(self.manifest["design"], later.DESIGN)
        raw = self.bundle["large"]
        self.assertEqual(raw["identity"]["model"], later.design()["models"]["large"])
        self.assertEqual(self.result["usage"], engine.usage(raw["rows"]))
        self.assertEqual(len({r["request"] for r in raw["rows"]}), len(raw["rows"]))
        self.assertEqual(len(self.result["rows"]), 16)
        self.assertEqual(self.result["transfer"]["total"], 16)
        log = self.result["log"]
        for pair in self.result["per_pair"]:
            left, right = (log[f"{pair['id']}-{bit}-erased"] for bit in (0, 1))
            self.assertEqual(left[2:], right[2:])
            self.assertLessEqual(pair["erased"], 1)

    def test_common_inputs_are_rechecked_against_the_original_ledger(self):
        shared = self.manifest["shared"]
        # The first orders and the fully repaired transfer inputs recur in both.
        self.assertGreaterEqual(shared["batches"], 32)
        self.assertGreaterEqual(shared["jobs"], 104)
        self.assertLessEqual(shared["batches"], len(self.bundle["ledger"]))
        old = archive.read(archive.ROOT / "ledger.json")["entries"]
        row = deepcopy(old[0])
        row["outputs"][0] = {"error": "invalid output JSON"}
        row["digest"] = later.hash_value([row["source"], row["outputs"]])
        with self.assertRaisesRegex(ValueError, "shared worker outputs"):
            later.overlap([row])

    def test_transfer_tasks_are_the_same_as_in_the_first_collection(self):
        with (
            patch.object(later.transfer, "manifest", return_value={}),
            self.assertRaisesRegex(ValueError, "transfer tasks"),
        ):
            later.check(self.bundle, self.manifest)

    def test_paired_settings_and_pass_counts_cover_the_same_services(self):
        diagnostics = later.handoff_counts(self.result)
        self.assertEqual(diagnostics["notes_containing_all_four_values"], 8)
        for field, row in diagnostics["day_30"].items():
            for arm in ("own", "erased"):
                summary = self.result["summary"][arm]["days"]["30"]
                self.assertEqual(row[arm], summary[field])
                self.assertEqual(row[arm], row["only_" + arm] + row["both"])
            self.assertEqual(
                row["only_own"] + row["only_erased"] + row["both"] + row["neither"],
                16,
            )
        changed = deepcopy(self.result)
        changed["log"]["p1-0-own"][2]["settings"]["width"][0] = "wrong"
        with self.assertRaisesRegex(ValueError, "authorization"):
            later.handoff_counts(changed)

    def test_each_viewer_describes_its_own_collection(self):
        original = later.relay_report.render({"models": {"pilot": {}}})
        self.assertIn("未运行 27B", original)
        added = later.relay_report.render({"models": {"large": self.result}})
        self.assertNotIn("未运行 27B", added)
        self.assertIn("补跑的 27B 记录", added)

    def test_stale_index_cannot_stand_in_for_a_checked_run(self):
        changed = deepcopy(self.manifest)
        changed["files"]["results"] = "a" * 64
        with self.assertRaisesRegex(ValueError, "index"):
            later.check(self.bundle, changed)

    def test_replay_rejects_different_request_even_with_an_updated_index(self):
        data = deepcopy(self.bundle)
        data["large"]["rows"][0]["request"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "altered response"):
            later.check(data, later.index(data))

    def test_replay_checks_worker_order_and_counts(self):
        extra = deepcopy(self.bundle)
        extra["ledger"].append(extra["ledger"][0])
        with self.assertRaisesRegex(ValueError, "unused"):
            later.check(extra, later.index(extra))
        modified = deepcopy(self.bundle)
        modified["results"]["summary"]["own"]["strict"] += 1
        with self.assertRaisesRegex(ValueError, "replay differs"):
            later.check(modified, later.index(modified))

    def test_wrong_model_and_existing_destination_stop_before_worker_execution(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch(
                "upkeepbench.relay.runtime.run_pinned",
                side_effect=AssertionError("unexpected worker"),
            ),
        ):
            folder = Path(temp)
            with self.assertRaisesRegex(ValueError, "new output"):
                later.build(later.ROOT / "large.json", folder, folder, 1)
            with self.assertRaisesRegex(ValueError, "registered"):
                later.build(
                    later.ROOT.parent / "granite.json", folder / "trial", folder, 1
                )
            self.assertEqual(list(folder.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
