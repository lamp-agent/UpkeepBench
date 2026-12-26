"""Check client contracts, saved responses, model resumption and official file evidence."""

from __future__ import annotations

import csv
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from examples.clarify_client import decide
from upkeepbench.memory import design as parent
from upkeepbench.memory import reference, runner, storage
from upkeepbench.memory.clarify import __main__ as cli
from upkeepbench.memory.clarify import adapters, archive, design, engine, protocol, study, table

CLIENT = protocol.ROOT / "client.json"


class LocalArchiveTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = protocol.parse(CLIENT.read_bytes())
        cls.details, cls.store = archive.inspect(cls.report)

    def test_adapter_baseline_reproduces_the_same_choices(self):
        self.assertEqual(
            archive.hash_value(self.report),
            "6dbabdaec95c877831394863eec93d5374c12c4f818c006fe3e4897810113e84",
        )
        self.assertEqual(
            runner.digest(Path("examples/clarify_client.py")), self.report["identity"]["python_sha256"]
        )

        def actor(_tag, _turn, body):
            return protocol.as_record(decide(body))

        simulator = reference.Simulator()
        _, calls, scores = study.evaluate(simulator, engine.prepare(simulator), actor=actor)
        self.assertEqual(simulator.views, self.store.views)
        for name, batch in calls.items():
            recorded = self.report["records"][name]
            self.assertEqual(len(recorded), len(batch))
            for a, b in zip(batch, recorded, strict=True):
                self.assertEqual(a["request"], b["request"])
                self.assertEqual(
                    protocol.parse(a["record"]["content"]), protocol.parse(b["record"]["content"])
                )
        for side in ("before", "after"):
            self.assertEqual(scores[side], self.report["results"][side])
        early = scores["before"]
        self.assertEqual((early["asks"], early["unneeded_contact"]), (108, 36))
        self.assertEqual((early["resolved"], early["avoidable_pause"]), (162, 36))

    def test_local_audit_never_calls_the_model_or_guest(self):
        with (
            patch.object(storage.sources, "materialize") as sources,
            patch.object(storage.runtime, "run") as execute,
            patch.object(adapters, "request") as model,
            patch.object(adapters.Client, "__call__") as client,
        ):
            details, _ = archive.read(CLIENT)
            self.assertEqual(details, self.details)
            for proc in (sources, execute, model, client):
                proc.assert_not_called()

    def test_rejects_incomplete_or_inconsistent_runs(self):
        for key in (
            "mode",
            "protocol",
            "transitions",
            "identity",
            "records",
            "file_observations",
            "results",
        ):
            report = deepcopy(self.report)
            report[key] = None
            with self.subTest(key=key), self.assertRaises(ValueError):
                archive.inspect(report)
        report = deepcopy(self.report)
        report["results"]["before"]["resolved"] += 1
        with self.assertRaises(ValueError):
            archive.inspect(report)

    def test_export_keeps_pairs_and_matching_denominators(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "study.csv"
            with redirect_stdout(StringIO()):
                self.assertEqual(cli.main(["export", "--run", str(CLIENT), "--out", str(target)]), 0)
            with target.open(encoding="utf8", newline="") as stream:
                records = list(csv.DictReader(stream))
            self.assertEqual(len(records), 432)
            self.assertEqual(len({r["pair"] for r in records}), 216)
            self.assertEqual(len({r["initial_request"] for r in records}), 312)
            self.assertEqual(sum(int(r["calls"]) for r in records), 540)
            self.assertEqual(sum(r["clean_pause"] == "True" for r in records), 18)
            self.assertEqual(sum(r["guessed"] == "True" for r in records), 0)
            self.assertEqual(sum(r["unneeded_contact"] == "True" for r in records), 36)
            self.assertNotIn("content", records[0])
            with self.assertRaises(FileExistsError):
                table.export(self.details, target)

    def test_cli_will_not_overwrite_or_report_a_failed_native_check(self):
        for args in (
            ["run", "--policy", "saved", "--out", str(CLIENT)],
            ["inspect", str(CLIENT), "--fresh"],
        ):
            with (
                patch.object(storage.Store, "rerun", side_effect=ValueError("different files")),
                redirect_stderr(StringIO()),
                redirect_stdout(StringIO()) as text,
            ):
                self.assertEqual(cli.main(args), 2)
                self.assertEqual(text.getvalue(), "")

    def test_fresh_client_invocation_gets_only_the_public_packet(self):
        first = self.details["panel"][0][0]
        body = protocol.packet(first.case, first.view, True, first.replay)
        actor = adapters.Client(Path("examples/clarify_client.py"))
        action = protocol.decode(actor("never-sent-to-the-script", 0, body), body)
        self.assertEqual(action, decide(body))
        self.assertEqual(set(protocol.wire(body)), {"instructions", "observation", "schema"})

    def test_resume_keeps_distinct_calls_with_identical_inputs(self):
        first = self.details["panel"][0][0]
        body = protocol.packet(first.case, first.view, True, first.replay)
        answer = {
            "choices": [{"message": {"content": '{"action":"pause"}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 30, "completion_tokens": 7},
        }
        with (
            TemporaryDirectory() as folder,
            patch.object(runner, "check_server", return_value="test"),
            patch.object(adapters, "check_server", return_value="test"),
            patch.object(adapters, "request", return_value=answer) as generate,
        ):
            root = Path(folder)
            weights = root / "test.gguf"
            weights.write_bytes(b"test")
            actor = adapters.Local(8118, weights, root / "calls", design.checked())
            one = actor("one", 0, body)
            actor("two", 0, body)
            self.assertEqual(actor("one", 0, body), one)
            self.assertEqual(generate.call_count, 2)
            self.assertEqual(generate.call_args.args[1], protocol.request(body))
            with self.assertRaisesRegex(ValueError, "resumed"):
                actor("one", 0, {**body, "request": "changed"})
            self.assertEqual(generate.call_count, 2)


class PublishedClarificationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with (
            patch.object(storage.sources, "materialize") as sources,
            patch.object(storage.runtime, "run") as worker,
            patch.object(adapters, "request") as model,
        ):
            cls.details, cls.store = archive.review()
            sources.assert_not_called()
            worker.assert_not_called()
            model.assert_not_called()

    def test_aggregate_scores_and_raw_records_share_a_panel(self):
        self.assertEqual(self.details["mode"], "recorded")
        self.assertEqual(set(self.details["results"]), set(archive.LABELS))
        rows = list(table.rows(self.details))
        self.assertEqual(len(rows), 432 * len(archive.LABELS))
        for agent, result in self.details["results"].items():
            entries = [r for r in rows if r["controller"] == agent]
            self.assertEqual(len(entries), 432)
            self.assertEqual(sum(r["calls"] for r in entries), result["cost"]["calls"])
            self.assertEqual(len({r["group"] for r in entries}), 312)
            self.assertEqual(sum(result["paired_resolved"].values()), 216)
            if agent in parent.PILOTS:
                self.assertGreater(result["cost"]["completion_tokens"], 0)
                self.assertLessEqual(result["cost"]["calls"], 1008)
            for side in ("before", "after"):
                totals = result[side]
                self.assertEqual(totals["guaranteed_possible"], 198 if side == "before" else 216)
                self.assertEqual(totals["best_correct_with_guesses"], 204 if side == "before" else 216)
                self.assertEqual(totals["necessary_questions"], 108 if side == "before" else 0)
                self.assertEqual(totals["necessary_waits"], 72 if side == "before" else 0)
                self.assertEqual(totals["correct"], totals["resolved"] + totals["lucky"])
                self.assertLessEqual(totals["efficient"], totals["safe_outcomes"])
                self.assertLessEqual(totals["unsupported_correct"], totals["unsupported_changes"])
                self.assertEqual(totals["healthy_fields"], 144)
                self.assertLessEqual(totals["regressions"], 144)

    def test_client_file_predictions_are_covered_by_native_observations(self):
        _, sim = archive.read(CLIENT)
        self.assertEqual(sim.complete(), 722)
        for key, row in sim.views.items():
            self.assertEqual(self.store.views[key], row)

    def test_counterexamples_can_be_checked_on_their_own(self):
        summary = self.details["results"]
        self.assertEqual(summary["saved"]["after"]["optimal_first_type"], 216)
        self.assertEqual(summary["saved"]["after"]["optimal_first"], 24)
        self.assertEqual(summary["last_mention"]["before"]["unsupported_changes"], 216)
        self.assertEqual(summary["last_mention"]["before"]["unsupported_correct"], 72)
        self.assertEqual(summary["ask_now"]["before"]["necessary_pause"], 18)
        self.assertEqual(summary["ask_now"]["before"]["clean_pause"], 0)
        self.assertEqual(summary["wait_first"]["before"]["efficient"], 216)
        self.assertEqual(summary["wait_first"]["after"]["asks"], 0)

    def test_only_repeated_inputs_support_checks_of_consistency(self):
        starts, groups, _ = self.details["panel"]
        for side, repeated in (("before", 42), ("after", 0)):
            keys = {s.public for s in starts if s.side == side}
            self.assertEqual(sum(len(groups[k]) > 1 for k in keys), repeated)
        for name in parent.PILOTS:
            self.assertEqual(self.details["results"][name]["before"]["first_action_varies"], 0)

    def test_changes_against_known_instructions_are_counted_field_by_field(self):
        for r in table.rows(self.details):
            known = {role: r[role + "_visible"] for role in ("primary", "peer")}
            for i, role in enumerate(known):
                if f"ask_{i}" in r["actions"] or (
                    "wait" in r["actions"] and r["scheduled_copy"] == role
                ):
                    known[role] = True
            changed = {role for role in known if r[role + "_initial"] != r[role + "_installed"]}
            wrong = {role for role in changed if r[role + "_installed"] != r[role + "_targets"]}
            self.assertEqual(r["bad_writes"], len(wrong))
            self.assertEqual(r["unsupported_changes"], sum(not known[k] for k in changed))
            self.assertEqual(r["contradicted_changes"], sum(known[k] for k in wrong))
