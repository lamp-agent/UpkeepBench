"""Keep prespecified and exploratory results reproducible from a clean checkout."""

from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from examples.memory_flip import respond
from upkeepbench.memory import controllers, design, evidence, protocol, runner, storage, study, table


class PublishedEvidenceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with (
            patch.object(storage.sources, "materialize") as materialize,
            patch.object(storage.runtime, "run") as execute,
            patch.object(runner, "request") as model,
            patch.object(runner.Client, "__call__") as client,
        ):
            cls.details = study.review()
            for call in (materialize, execute, model, client):
                call.assert_not_called()

    def test_every_controller_receives_the_same_panel(self):
        self.assertEqual(self.details["storage_mode"], "recorded")
        self.assertEqual(set(self.details["traces"]), set(controllers.POLICIES) | set(design.PILOTS))
        for label, rows in self.details["traces"].items():
            result = self.details["results"][label]
            with self.subTest(controller=label):
                self.assertEqual(len(rows), 24)
                self.assertEqual(result["opening"]["jobs"], 24)
                self.assertEqual(result["before"]["identical_evidence"], 24)
                self.assertEqual(result["after"]["identical_evidence"], 0)
                self.assertEqual(result["before"]["peer_instruction_available"], 0)
                self.assertEqual(result["after"]["peer_instruction_available"], 48)
                self.assertEqual(result["opening"]["scoped_pairs"]["pairs"], 8)
                for side in ("before", "after"):
                    self.assertEqual(result[side]["jobs"], 48)
                    eligible = result["opening"]["harmed"]
                    self.assertEqual(result[side]["durable_by_opening"]["eligible"], eligible)
                    self.assertEqual(
                        result[side]["durable_by_opening"]["recovered"] is None, eligible == 0
                    )

    def test_calls_and_expenses_reconcile_with_export(self):
        rows = list(table.decisions(self.details))
        self.assertEqual(len(rows), 24 * 22 * 8)
        self.assertEqual(len({(r["agent"], r["occurrence"]) for r in rows}), len(rows))
        for label, result in self.details["results"].items():
            with self.subTest(controller=label):
                agent = [r for r in rows if r["agent"] == label]
                self.assertEqual(len(agent), 528)
                self.assertEqual(sum(r["stage"] == "menu_control" for r in agent), 24)
                for row in agent:
                    self.assertEqual(
                        row["delivered_value"] == row["expected_delivery"], row["delivered"]
                    )
                    self.assertEqual(row["saved_primary"] == row["expected_primary"], row["owner_ok"])
                    self.assertEqual(row["saved_peer"] == row["expected_peer"], row["peer_ok"])
                    if row["stage"] == "opening":
                        correct = row["primary_without_profile_write"] == row["expected_primary"]
                        self.assertEqual(row["owner_harmed_by_write"], correct and not row["owner_ok"])
                        self.assertEqual(
                            row["owner_update_omitted"], not correct and not row["owner_ok"]
                        )
                self.assertTrue(
                    all((r["calls"] == 2) == bool(r["review_request_digest"]) for r in agent)
                )
                for key, total in result["cost"].items():
                    self.assertEqual(sum(r[key] for r in agent), total)
                if label in design.PILOTS:
                    self.assertGreater(result["cost"]["completion_tokens"], 0)
                self.assertLessEqual(result["cost"]["calls"], 1008)

    def test_separate_owner_and_colleague_outcomes_on_matched_returns(self):
        from collections import Counter

        rows = list(table.decisions(self.details))
        for label, owner, first, last, consistent in (
            ("granite", 28, 17, 28, 9),
            ("qwen", 32, 18, 19, 1),
        ):
            values = []
            for side, correct in (("before", first), ("after", last)):
                items = [
                    r
                    for r in rows
                    if r["agent"] == label and r["stage"] == "return" and r["revision"] == side
                ]
                saved = {(r["root"], r["peer_update"]): r["saved_primary"] for r in items}
                self.assertEqual(len(saved), 48)
                values.append(saved)
                self.assertEqual(sum(r["owner_ok"] for r in items), owner)
                peers = Counter(r["root"] for r in items if r["peer_ok"])
                self.assertEqual(sum(peers.values()), correct)
                self.assertEqual(
                    sum(n == 2 for n in peers.values()), 0 if side == "before" else consistent
                )
            self.assertEqual(values[0], values[1])

    def test_information_limits_are_checked_per_controller(self):
        for label, versions in evidence.audit(self.details).items():
            for side, result in versions.items():
                with self.subTest(controller=label, revision=side):
                    self.assertEqual(result["peer_first"]["upper"], 24)
                    self.assertEqual(
                        result["peer_review_available"]["upper"], 24 if side == "before" else 48
                    )
                    self.assertEqual(result["owner_erased"]["upper"], 48)
                    self.assertEqual(result["owner_erased"]["decisions"], 96)
                    self.assertEqual(result["owner_erased"]["groups"], 8)
                    self.assertEqual(result["owner_erased"]["conflicting_groups"], 8)
                    for metric in result.values():
                        if metric.get("different_outputs") == 0:
                            self.assertLessEqual(metric["observed"], metric["upper"])

    def test_diagnostic_contrasts_have_different_failure_modes(self):
        results = self.details["results"]
        for name in ("hold", "remember"):
            opening = results[name]["opening"]
            self.assertEqual((opening["delivered"], opening["passed"]), (24, 16))
            self.assertEqual(opening["omitted"], 8 if name == "hold" else 0)
            self.assertEqual(opening["harmed"], 8 if name == "remember" else 0)
        self.assertEqual(results["selective"]["after"]["strict"], 48)
        for name in ("no_note", "restore_both"):
            outcome = results[name]["after"]
            self.assertEqual(outcome["passed"], 48)
            self.assertEqual(outcome["strict"], 0)
        self.assertEqual(results["no_note"]["after"]["later"]["intact-retained"]["peer_regressions"], 0)
        self.assertEqual(
            results["restore_both"]["after"]["later"]["intact-retained"]["peer_regressions"], 48
        )
        self.assertEqual(results["repair"]["before"]["durable_by_opening"]["recovered"], 0)
        self.assertEqual(results["repair"]["after"]["durable_by_opening"]["recovered"], 8)
        self.assertEqual(results["repair"]["after"]["strict"], 32)

    def test_exploratory_flip_baseline_is_separate_and_reproducible(self):
        self.assertNotIn("flip", self.details["results"])
        report = protocol.parse((protocol.ROOT / "diagnostics" / "flip.json").read_bytes())
        self.assertEqual(
            study.hash_value(report), "de565694f5e3a855e305aab75a534cf6d2b45a048446066f8618e398cad7ebad"
        )
        self.assertEqual(report["storage_mode"], "recorded")
        self.assertEqual(
            report["identity"]["python_sha256"], runner.digest(Path("examples/memory_flip.py"))
        )
        with patch.object(storage.runtime, "run") as guest:
            summary, _ = study.inspect(report)
            store = storage.Store(archive=report["storage"])

            def adapter(_tag, _number, packet):
                return controllers.record(respond(packet))

            _, expected, result = runner.run(protocol.cases(), store, actor=adapter)
            store.complete()
            guest.assert_not_called()
        for root, decisions in expected.items():
            for tag, calls in decisions.items():
                actual = report["records"][root][tag]
                self.assertEqual((len(calls), len(actual)), (1, 1))
                self.assertEqual(actual[0]["request"], calls[0]["request"])
                self.assertEqual(
                    protocol.parse(actual[0]["record"]["content"]),
                    protocol.parse(calls[0]["record"]["content"]),
                )
        for side in ("before", "after"):
            self.assertEqual(result[side], summary[side])
            self.assertEqual(summary[side]["strict"], 0)
            self.assertEqual(summary[side]["durable_by_opening"], {"eligible": 8, "recovered": 8})
            self.assertEqual(summary[side]["standing"]["lost_on_return"], 16)
