"""Check the Nanobot adapter offline, including branches which share their opening."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.compare import compare_files
from upkeepbench.compare import compare_runs as compare
from upkeepbench.lab.guest import canonical
from upkeepbench.native.nanobot import contract, panel, providers, study


class NanobotComparisonTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = study.review()
        cls.base = cls.docs["scripted"]

    def test_untagged_native_files_must_be_complete_and_verified(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "base.json"
            path.write_text(canonical(self.base), encoding="utf8")
            same = compare_files(path, path)
        self.assertEqual(same["status"], "clear")
        self.assertEqual(same["summary"]["paths"]["both"], 4)
        for key in ("counts", "paths", "protocol"):
            partial = self.base.copy()
            partial.pop(key)
            with self.assertRaisesRegex(ValueError, "complete Nanobot"):
                compare(self.base, partial)
        with self.assertRaises(ValueError):
            compare(self.base, {**self.base, "counts": {}})

    def test_shared_opening_is_counted_once_even_when_sync_masks_damage(self):
        result = compare(self.base, self.docs["overwrite"])
        count = result["summary"]
        self.assertEqual(count["cases"], 10)
        self.assertEqual(result["groups"]["opening"]["cases"], 2)
        self.assertEqual(count["costs"]["base"]["calls"], 36)
        self.assertEqual(count["costs"]["base"]["tool_calls"], 26)
        self.assertEqual(count["paths"]["lost"], 3)
        self.assertEqual(count["new_damage"], 1)
        self.assertEqual(result["cases"]["once"]["new_damage"], ["Quinn"])
        path = result["tasks"]["once/sync"]
        self.assertEqual(path["lost"], ["opening"])
        self.assertTrue(path["recovery"]["candidate"]["sync_helped"])
        self.assertFalse(path["recovery"]["candidate"]["repaired_on_return"])
        self.assertEqual(
            result["cases"]["once/kept/fresh"]["first_divergence"], {"key": "once", "turn": 2}
        )

    def test_peer_rollback_and_later_service_loss_share_the_same_first_fork(self):
        result = compare(self.base, self.docs["rollback"])
        self.assertEqual(result["summary"]["paths"]["lost"], 4)
        branch = result["tasks"]["lasting/sync"]
        self.assertTrue(branch["recovery"]["candidate"]["repair_survived"])
        self.assertEqual(branch["first_divergence"], "resume")
        self.assertEqual(branch["first_failure"], {"base": None, "candidate": "resume"})
        resume = result["cases"]["lasting/sync/resume"]
        self.assertTrue(resume["same_start"])
        self.assertEqual(resume["new_damage"], ["Jules"])
        self.assertIn("peer_protected", resume["lost_checks"])
        later = result["cases"]["lasting/sync/fresh"]
        self.assertFalse(later["same_start"])
        self.assertIn("filed_freight", later["lost_checks"])
        self.assertEqual(later["first_divergence"], resume["first_divergence"])

    def test_incompatible_runtime_and_changed_evidence_stop_comparison(self):
        other = deepcopy(self.base)
        other["runtime"]["python"] = "3.12.1" if other["runtime"]["python"] != "3.12.1" else "3.12.2"
        with self.assertRaisesRegex(ValueError, "environment"):
            compare(self.base, other)
        forged = deepcopy(self.base)
        forged["turns"]["lasting/sync/resume"]["files"][contract.ROUTES] = "{}"
        with self.assertRaises(ValueError):
            compare(self.base, forged)

    def test_exhausting_a_budget_cannot_create_an_extra_provider_call(self):
        identity = {"name": "local", "server": "test", "weights_sha256": "1" * 64}

        def repeat_reads(_):
            return {
                "content": canonical({"action": "read"}),
                "finish": "stop",
                "usage": {"prompt_tokens": 120, "completion_tokens": 9, "elapsed_ms": 2},
            }

        def exercise(turn):
            while turn.respond() is not None:
                pass

        fixture = panel.panel(identity, execute=exercise, actor=repeat_reads)
        doc = {
            "protocol": self.base["protocol"],
            "runtime": self.base["runtime"],
            "provider": identity,
            **fixture,
        }
        with patch.object(providers.Local, "__call__", side_effect=AssertionError):
            result = compare(self.base, doc)
        self.assertEqual(result["summary"]["costs"]["candidate"]["calls"], 10 * contract.CALLS)
        first = result["cases"]["once"]["candidate"]
        self.assertEqual(len(first["steps"]), contract.CALLS)
        self.assertFalse(first["checks"]["valid"])
        self.assertNotIn("server", result["actors"]["candidate"])
