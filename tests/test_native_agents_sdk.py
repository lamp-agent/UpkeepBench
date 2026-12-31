"""Rebuild file effects and SQLite transcripts without an SDK installation or model."""

from __future__ import annotations

import io
import json
import os
import sqlite3
from contextlib import closing, redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical
from upkeepbench.native.agents_sdk import __main__ as cli
from upkeepbench.native.agents_sdk import runtime, study, validation
from upkeepbench.native.nanobot import contract, panel, providers
from upkeepbench.native.nanobot import study as nanobot


class FilingSDK(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = nanobot.review()
        cls.records = study.review()

    def test_each_control_matches_all_ten_saved_workspaces(self):
        expected = {"scripted": (4, 72), "overwrite": (1, 72), "rollback": (0, 78)}
        for name, (passes, rows) in expected.items():
            case, original = self.records[name], self.reference[name]
            self.assertEqual(case["counts"]["passed"], passes)
            self.assertEqual(case["paths"], original["paths"])
            self.assertEqual(case["source_digest"], hash_value(original))
            self.assertEqual(case["runtime"]["versions"]["openai-agents"], validation.SDK)
            self.assertEqual(len(case["observations"]), 10)
            self.assertEqual(sum(len(s["new_items"]) for s in case["observations"].values()), rows)
            self.assertNotIn("elapsed_ms", case["counts"])
            for tag, receipt in case["observations"].items():
                self.assertEqual(receipt["files"], original["turns"][tag]["files"])
                items = receipt["new_items"]
                self.assertEqual(items[0]["role"], "user")
                self.assertEqual(items[-1]["role"], "assistant")
                tools = original["turns"][tag]["tools"]
                self.assertEqual(len(items), 2 + 2 * len(tools))
                for i, step in enumerate(tools):
                    invocation, result = items[2 * i + 1 : 2 * i + 3]
                    spec = contract.tool(step["choice"])
                    self.assertEqual(invocation["name"], spec["name"])
                    self.assertEqual(invocation["arguments"], canonical(spec["arguments"]))
                    self.assertEqual(invocation["call_id"], result["call_id"])
                    self.assertEqual(result["output"], canonical(step["result"]))

    def test_new_conversation_preserves_the_previous_session(self):
        rows = self.records["rollback"]["observations"]
        after = rows["lasting/sync/resume"]
        fresh = rows["lasting/sync/fresh"]
        self.assertEqual(after["chat"], "orders")
        self.assertEqual(fresh["chat"], "next")
        self.assertEqual(after["history_digests"]["orders"], fresh["history_digests"]["orders"])
        self.assertNotEqual(fresh["history_digests"]["orders"], fresh["history_digests"]["next"])
        self.assertEqual(fresh["new_items"][0]["content"], panel.FRESH)
        self.assertIn("Maple/freight.txt", fresh["files"])
        self.assertNotIn("Willow/freight.txt", fresh["files"])

    def test_controls_require_exact_source_tool_session_file_and_score(self):
        for keys, value in (
            (("protocol",), "older"),
            (("source_digest",), "bad"),
            (("runtime", "versions", "openai-agents"), "0"),
            (("observations", "once", "new_items", 1, "arguments"), "{}"),
            (("observations", "lasting/kept/resume", "new_items", 2, "call_id"), "another"),
            (("observations", "lasting/kept/fresh", "history_digests", "orders"), "bad"),
            (("observations", "once", "files", "routes.json"), "{}"),
            (("paths", "once/kept", "passed"), 1),
            (("counts", "passed"), 0),
        ):
            doc = deepcopy(self.records["scripted"])
            child = doc
            for k in keys[:-1]:
                child = child[k]
            child[keys[-1]] = value
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                study.inspect(doc)

    def test_previously_recorded_decisions_do_not_invoke_a_live_model(self):
        source = deepcopy(self.reference["scripted"])
        source["provider"] = {"name": "local", "server": "unit-fixture", "weights_sha256": "a" * 64}
        for turn in source["turns"].values():
            for call in turn["calls"]:
                call["record"]["usage"].update(prompt_tokens=10, completion_tokens=4)
        n = source["counts"]["provider_calls"]
        source["counts"].update(prompt_tokens=n * 10, completion_tokens=n * 4)
        report = deepcopy(self.records["scripted"])
        report["source"] = source
        report["source_digest"] = hash_value(source)
        with (
            patch.object(providers.Local, "__call__", side_effect=AssertionError),
            patch.object(runtime.subprocess, "Popen", side_effect=AssertionError),
        ):
            self.assertEqual(study.inspect(report)["passed"], 4)
            source["turns"]["once"]["calls"][0]["request"] = "bad"
            report["source_digest"] = hash_value(source)
            with self.assertRaises(ValueError):
                study.inspect(report)

    def test_early_invalid_action_and_exhausted_budget_remain_failures(self):
        who = {"name": "local", "server": "unit-fixture", "weights_sha256": "a" * 64}

        def provider(view):
            return {
                "content": "{" if "printer" in view["invoices"] else canonical({"action": "read"}),
                "finish": "stop",
                "usage": {"prompt_tokens": 10, "completion_tokens": 1, "elapsed_ms": 0},
            }

        def emulate(turn):
            while turn.respond() is not None:
                pass

        trace = panel.panel(who, actor=provider, execute=emulate)
        source = {
            "protocol": nanobot.checked(),
            "provider": who,
            "runtime": self.reference["scripted"]["runtime"],
            **trace,
        }
        nanobot.inspect(source)
        result = study._projection(source, None)
        self.assertEqual(result["counts"]["passed"], 0)
        self.assertEqual(len(result["observations"]["once"]["new_items"]), 2)
        self.assertEqual(
            len(result["observations"]["once/kept/resume"]["new_items"]), 2 + 2 * contract.CALLS
        )
        self.assertEqual(trace["turns"]["once"]["stop"], "invalid")
        self.assertEqual(trace["turns"]["once/kept/resume"]["stop"], "budget")

    def test_offline_cli_and_expected_flags(self):
        text = io.StringIO()
        with (
            patch.object(runtime.subprocess, "Popen", side_effect=AssertionError),
            redirect_stdout(text),
        ):
            self.assertEqual(cli.main(["plan"]), 0)
            self.assertEqual(cli.main(["check", "--paths"]), 0)
            with redirect_stderr(text):
                self.assertEqual(cli.main(["check", "--fresh"]), 2)
                self.assertEqual(cli.main(["check", "--python", "x"]), 2)
        self.assertIn("complete paths 4/4", text.getvalue())
        self.assertIn("travel Birch", text.getvalue())

    def test_environment_never_forwards_caller_configuration(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test", "OPENAI_AGENTS_DISABLE_TRACING": "0"}):
            env = runtime.environment("isolated")
        self.assertNotIn("OPENAI_API_KEY", env)
        self.assertEqual(env["OPENAI_AGENTS_DISABLE_TRACING"], "1")
        self.assertEqual(env["HOME"], "isolated")
        self.assertEqual(env["TEMP"], "isolated")
        self.assertNotIn("pywin32", validation.dependencies("linux"))
        self.assertIn("pywin32", validation.dependencies("win32"))

    def test_independent_reader_rejects_an_item_without_a_session_or_untracked_file(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "files").mkdir()
            with closing(sqlite3.connect(root / "sessions.db")) as db, db:
                db.executescript(
                    "CREATE TABLE agent_sessions(session_id TEXT);"
                    "CREATE TABLE agent_messages(id INT, session_id TEXT, message_data TEXT);"
                )
                db.execute(
                    "INSERT INTO agent_messages VALUES(1,?,?)", ("lost", json.dumps({"role": "user"}))
                )
            with self.assertRaisesRegex(ValueError, "without a session"):
                runtime.disk(root)
            (root / "untracked").touch()
            with self.assertRaisesRegex(ValueError, "unrecognized"):
                runtime.disk(root)
