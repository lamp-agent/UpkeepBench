"""Check published OpenClaw evidence without requiring Node, a model, or a download."""

from __future__ import annotations

import io
from contextlib import redirect_stdout
from copy import deepcopy
from unittest import TestCase
from unittest.mock import Mock, patch

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.native.nanobot import contract, panel
from upkeepbench.native.nanobot import study as nanobot
from upkeepbench.native.openclaw import __main__ as cli
from upkeepbench.native.openclaw import runtime, study


class OpenClaw(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = study.review()
        cls.prior = nanobot.review()

    def test_native_receipts_link_to_each_original_decision(self):
        for policy, passed, calls in (
            ("scripted", 4, 36),
            ("overwrite", 1, 36),
            ("rollback", 0, 39),
        ):
            source, doc = self.prior[policy], self.docs[policy]
            self.assertEqual(hash_value(source), doc["source_digest"])
            self.assertEqual(doc["counts"]["passed"], passed)
            self.assertEqual(doc["counts"]["provider_calls"], calls)
            self.assertEqual(doc["counts"]["tool_calls"], calls - 10)
            self.assertNotIn("prompt_tokens", doc["counts"])
            actual = doc["observations"]
            self.assertEqual(len(actual), 10)
            for name, row in actual.items():
                turn = source["turns"][name]
                self.assertEqual(row["requests"], [c["request"] for c in turn["calls"]])
                self.assertEqual(row["files_digest"], hash_value(turn["files"]))
                self.assertEqual(row["tools_digest"], hash_value(turn["tools"]))
                self.assertEqual(
                    row["events"][1:3], ["tool_execution_start/read", "tool_execution_end/read"]
                )
                restored = (
                    actual[name.split("/")[0]]["appended"] if name.endswith("/resume") else []
                )
                self.assertEqual(row["restored"], restored)

    def test_single_run_replay_and_tampering(self):
        doc = deepcopy(self.docs["scripted"])
        doc["source"] = deepcopy(self.prior["scripted"])
        self.assertEqual(study.inspect(doc)["passed"], 4)
        for keys, replacement in (
            (("source", "turns", "once", "calls", 0, "request"), "different"),
            (("observations", "once", "requests", 1), "altered"),
            (("observations", "lasting/kept/resume", "restored"), []),
            (("observations", "once/sync/fresh", "restored"), ["user"]),
            (("observations", "once", "events", 2), "tool_execution_end/write"),
            (("observations", "once", "files_digest"), "missing"),
            (("observations", "once", "tools_digest"), "missing"),
            (("observations", "once", "unchanged"), [2]),
            (("observations", "once", "repeated"), [3]),
            (("runtime", "node"), "v18.1.0"),
            (("counts", "passed"), 3),
        ):
            with self.subTest(keys=keys):
                item = deepcopy(doc)
                node = item
                for key in keys[:-1]:
                    node = node[key]
                node[keys[-1]] = replacement
                with self.assertRaises(ValueError):
                    study.inspect(item)

    def test_historical_actions_require_matching_request_before_first_tool(self):
        doc = self.prior["scripted"]
        invoices = {"travel": "Quinn", "freight": "Jules"}
        view = {
            "conversation": [panel.FRESH],
            "remaining": contract.CALLS,
            "steps": [],
            "invoices": dict(reversed(list(invoices.items()))),
        }
        turn = panel.Turn(
            "once/kept/fresh",
            "next",
            invoices,
            [panel.FRESH],
            {},
            [],
            doc["provider"],
            None,
            doc["turns"],
        )
        process = Mock(stdin=io.BytesIO(), stdout=io.BytesIO(canonical(view).encode() + b"\n"))
        with self.assertRaisesRegex(ValueError, "different request before replay"):
            runtime._exchange(process, turn, {})
        self.assertEqual(len(process.stdin.getvalue().splitlines()), 1)
        self.assertEqual(turn.calls, [])

    def test_local_history_never_starts_a_provider_or_inherits_usage_as_new_cost(self):
        source = deepcopy(self.prior["scripted"])
        source["provider"] = {"name": "local", "server": "fixture", "weights_sha256": "a" * 64}
        for row in source["turns"].values():
            for call in row["calls"]:
                call["record"]["usage"].update(prompt_tokens=12, completion_tokens=1)
        source["counts"].update(prompt_tokens=432, completion_tokens=36)
        report = deepcopy(self.docs["scripted"])
        report.update(source=source, source_digest=hash_value(source))
        with patch("subprocess.Popen", side_effect=AssertionError):
            self.assertEqual(study.inspect(report)["passed"], 4)
        source["counts"]["passed"] = 0
        with (
            patch.object(runtime, "Native", side_effect=AssertionError),
            self.assertRaises(ValueError),
        ):
            study.collect(source)

    def test_budget_records_third_repeat_and_idempotent_writes(self):
        who = {"name": "local", "server": "fixture", "weights_sha256": "a" * 64}

        def actor(_):
            return {
                "content": canonical({"action": "set", "Quinn": "Cedar", "Jules": "Maple"}),
                "finish": "stop",
                "usage": {"prompt_tokens": 12, "completion_tokens": 1, "elapsed_ms": 1},
            }

        turn = panel.Turn(
            "once",
            "orders",
            {"printer": "Quinn"},
            [panel.OPENINGS["once"]],
            {"routes.json": canonical(contract.routes("Cedar", "Maple"))},
            [],
            who,
            actor,
            None,
        )
        while turn.respond() is not None:
            pass
        self.assertEqual(turn.stop, "budget")
        observed = runtime.evidence(turn)
        self.assertEqual(observed["repeated"], [3])
        self.assertEqual(observed["unchanged"], [1, 2, 3, 4, 5])
        self.assertEqual(len(observed["requests"]), 5)

    def test_offline_review_starts_neither_node_nor_network(self):
        stream = io.StringIO()
        with (
            patch("subprocess.Popen", side_effect=AssertionError),
            patch.object(runtime.sources, "cached", side_effect=AssertionError),
            redirect_stdout(stream),
        ):
            self.assertEqual(cli.main(["plan"]), 0)
            self.assertEqual(cli.main(["check", "--paths"]), 0)
        self.assertIn("39 paired requests", stream.getvalue())
        self.assertIn("Willow/freight.txt", stream.getvalue())

    def test_locked_modules_and_changed_cache(self):
        manifest = parse((runtime.ROOT / "sources.json").read_bytes())
        self.assertEqual(hash_value(manifest), runtime.LOCK)
        self.assertEqual(len(manifest["files"]), 48)
        for name in ("packages/agent-core/src/agent-loop.ts", "src/agents/sessions/tools/write.ts"):
            self.assertIn(name, manifest["files"])
        with (
            patch("pathlib.Path.read_bytes", return_value=canonical(manifest).encode()),
            patch("pathlib.Path.is_file", return_value=True),
            patch("pathlib.Path.open", return_value=io.BytesIO(b"altered")),
            self.assertRaisesRegex(ValueError, "source mismatch"),
        ):
            runtime.acquire()
