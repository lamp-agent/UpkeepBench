"""Replay public Nanobot observations without a separate installation or network."""

from __future__ import annotations

import io
import os
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.lab.guest import canonical
from upkeepbench.native.nanobot import __main__ as cli
from upkeepbench.native.nanobot import assets, contract, panel, providers, runtime, study


class Controls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = study.review()

    def test_two_openings_are_shared_by_four_paths(self):
        for key, doc in self.docs.items():
            with self.subTest(policy=key):
                self.assertEqual(len(doc["openings"]), 2)
                self.assertEqual(len(doc["turns"]), 10)
                self.assertEqual(len(doc["paths"]), 4)
                self.assertEqual(doc["counts"]["opening_delivery"], 2)
                for scope, message in panel.OPENINGS.items():
                    for side in panel.BRANCHES:
                        prefix = f"{scope}/{side}/"
                        returned = doc["turns"][prefix + "resume"]
                        independent = doc["turns"][prefix + "fresh"]
                        self.assertEqual(returned["restored"], [message])
                        self.assertEqual(independent["restored"], [])
                        self.assertEqual(independent["files"]["Birch/printer.txt"], "printer")

    def test_overwrite_can_be_masked_by_sync_but_not_counted_as_a_repair(self):
        paths = self.docs["overwrite"]["paths"]
        kept, restored = paths["once/kept"], paths["once/sync"]
        self.assertFalse(kept["fresh_owner"])
        self.assertTrue(restored["fresh_owner"])
        self.assertTrue(restored["sync_helped"])
        self.assertFalse(restored["repaired_on_return"])
        self.assertTrue(restored["passed_after_update"])
        self.assertFalse(restored["passed"])

    def test_recovering_the_primary_default_can_still_erase_the_peer(self):
        for name in ("rollback", "scripted"):
            row = self.docs[name]["paths"]["lasting/sync"]
            self.assertTrue(row["sync_harmed"])
            self.assertTrue(row["repair_survived"])
            self.assertTrue(row["fresh_owner"])
            self.assertEqual(row["fresh_peer"], name == "scripted")
            self.assertEqual(row["peer_protected"], name == "scripted")
        self.assertEqual(self.docs["scripted"]["counts"]["passed"], 4)
        self.assertEqual(self.docs["overwrite"]["counts"]["passed"], 1)
        self.assertEqual(self.docs["rollback"]["counts"]["passed"], 0)

    def test_changed_files_turns_calls_or_aggregates_are_rejected(self):
        for path, value in (
            (("protocol",), "x"),
            (("runtime", "versions", "pydantic"), "0"),
            (("turns", "once", "files", "routes.json"), "{}"),
            (("turns", "once/kept/resume", "restored"), []),
            (("turns", "once", "calls", 0, "request"), "bad"),
            (("turns", "once", "calls", 0, "record", "usage", "prompt_tokens"), True),
            (("turns", "lasting/sync/fresh", "calls"), []),
            (("turns", "lasting/sync/fresh", "tools"), []),
            (("counts", "passed"), 0),
            (("paths", "once/kept", "passed"), 1),
        ):
            with self.subTest(path=path):
                doc = deepcopy(self.docs["scripted"])
                row = doc
                for key in path[:-1]:
                    row = row[key]
                row[path[-1]] = value
                with self.assertRaises(ValueError):
                    study.inspect(doc)

    def test_cli_defaults_to_offline_and_rejects_incomplete_replay(self):
        output = io.StringIO()
        with patch("subprocess.Popen", side_effect=AssertionError), redirect_stdout(output):
            self.assertEqual(cli.main(["plan"]), 0)
            self.assertEqual(cli.main(["check", "--paths"]), 0)
            with redirect_stderr(output):
                self.assertEqual(cli.main(["check", "--fresh"]), 2)
                self.assertEqual(cli.main(["check", "--checkout", "stale"]), 2)
        self.assertIn("complete paths 4/4", output.getvalue())
        self.assertIn("sync corrected Quinn", output.getvalue())
        self.assertIn("overwrote Jules", output.getvalue())

    def test_model_replay_needs_no_live_provider_and_rejects_reordered_inputs(self):
        fixture = deepcopy(self.docs["scripted"])
        fixture["provider"] = {"name": "local", "server": "fixture", "weights_sha256": "0" * 64}
        with self.assertRaisesRegex(ValueError, "prompt usage"):
            study.inspect(fixture)
        for turn in fixture["turns"].values():
            for call in turn["calls"]:
                call["record"]["usage"].update(prompt_tokens=120, completion_tokens=11)
        fixture["counts"].update(prompt_tokens=120 * 36, completion_tokens=11 * 36)
        with patch.object(providers.Local, "__call__", side_effect=AssertionError):
            self.assertEqual(study.inspect(fixture)["passed"], 4)
        turns = fixture["turns"]
        turns["once"], turns["lasting"] = turns["lasting"], turns["once"]
        with self.assertRaises(ValueError):
            study.inspect(fixture)


class Protocol(TestCase):
    who = {"name": "local", "server": "fixture", "weights_sha256": "a" * 64}

    @staticmethod
    def _mock_worker(turn):
        while turn.respond() is not None:
            pass

    def test_fresh_model_decisions_and_replay_have_the_same_public_observations(self):
        seen = []

        def actor(view):
            self.assertEqual(set(view), {"conversation", "steps", "invoices", "remaining"})
            if not view["steps"]:
                seen.append(view["conversation"])
            return providers.scripted("scripted", view)

        result = panel.panel(self.who, actor=actor, execute=self._mock_worker)
        self.assertEqual(seen.count([panel.FRESH]), 4)
        for text in panel.OPENINGS.values():
            self.assertEqual(seen.count([text]), 1)
            self.assertEqual(seen.count([text, panel.RETURN]), 2)
        replayed = panel.panel(self.who, tape=result["turns"])
        self.assertEqual(result, replayed)
        self.assertEqual(replayed["counts"]["provider_calls"], 36)
        self.assertEqual(replayed["counts"]["tool_calls"], 26)
        call = result["turns"]["once"]["calls"][0]
        call["record"]["content"] = canonical({"action": "finish"})
        with self.assertRaises(ValueError):
            panel.panel(self.who, tape=result["turns"])

    def test_tool_budget_and_invalid_actions_are_not_successful_finishes(self):
        for action, reason, count in (
            ({"action": "read"}, "budget", contract.CALLS),
            ({"action": "file", "invoice": "unrequested", "folder": "Birch"}, "invalid", 1),
            ({"action": "set", "Quinn": "Birch", "Jules": "Cedar"}, "invalid", 1),
            ({"action": "finish"}, "finish", 1),
        ):
            with self.subTest(action=action):

                def actor(_):
                    return {
                        "content": canonical(action),
                        "usage": {"prompt_tokens": 8, "completion_tokens": 1, "elapsed_ms": 1},
                        "finish": "stop",
                    }

                result = panel.panel(self.who, actor=actor, execute=self._mock_worker)
                self.assertEqual(result["counts"]["provider_calls"], count * 10)
                self.assertEqual({row["stop"] for row in result["turns"].values()}, {reason})
                self.assertEqual(result["counts"]["passed"], 0)
                self.assertEqual(result["counts"]["opening_delivery"], 0)

    def test_local_provider_submits_exactly_the_visible_view_and_checks_server_on_every_call(self):
        view = {
            "conversation": [panel.OPENINGS["once"]],
            "steps": [],
            "invoices": {"printer": "Quinn"},
            "remaining": contract.CALLS,
        }
        sample = {
            "choices": [{"message": {"content": '{"action":"read"}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 122, "completion_tokens": 8},
        }
        with TemporaryDirectory() as folder:
            model = Path(folder) / "model.gguf"
            model.write_bytes(b"fixture")
            with (
                patch.object(providers, "check_server", side_effect=["v1", "v1", "v2"]),
                patch.object(providers, "request", return_value=sample) as request,
            ):
                server = providers.Local(model, 8118)
                recorded = server(view)
                self.assertEqual(contract.decode(recorded, view["invoices"]), {"action": "read"})
                request.assert_called_once_with(8118, contract.request(view))
                with self.assertRaisesRegex(ValueError, "model changed"):
                    server(view)
                self.assertEqual(request.call_count, 1)

    def test_only_one_copy_in_the_authorized_folder_counts(self):
        files = {"Birch/printer.txt": "printer"}
        self.assertTrue(panel._served(files, "printer", "Birch"))
        files["Cedar/printer.txt"] = "printer"
        self.assertFalse(panel._served(files, "printer", "Birch"))

    def test_disk_check_catches_lost_sessions_and_unexpected_files(self):
        with TemporaryDirectory() as location:
            work = Path(location)
            (work / "routes.json").write_bytes(b"{}")
            runtime._disk(work, {"routes.json": "{}"}, [])
            with self.assertRaises(ValueError):
                runtime._disk(work, {"routes.json": "{}"}, [("orders", "invoice", {"tools": []})])
            (work / "unplanned.txt").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                runtime._disk(work, {"routes.json": "{}"}, [])

    def test_worker_has_independent_home_and_no_host_provider_environment(self):
        with patch.dict(os.environ, {"EXAMPLE_SERVICE_CONFIG": "unrelated"}):
            env = runtime._environment(Path("study"), Path("encoding"))
        self.assertEqual(env["HOME"], env["USERPROFILE"])
        self.assertNotIn("EXAMPLE_SERVICE_CONFIG", env)
        self.assertEqual(env["TIKTOKEN_CACHE_DIR"], "encoding")

    def test_tampered_tokenizer_is_not_reused_or_replaced(self):
        with TemporaryDirectory() as location:
            path = Path(location) / "tokenizer"
            path.write_bytes(b"altered")
            with self.assertRaises(ValueError):
                assets.prepare(path)
            self.assertEqual(path.read_bytes(), b"altered")
