"""End-to-end checks on a single service, including both initial settings."""

import csv
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from upkeepbench.incidents.study import save
from upkeepbench.memory import __main__ as cli
from upkeepbench.memory import design, evidence, protocol, reference, runner, storage, study, table


class MemoryRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Exercise the exact native reads of this service without needing a container.
        source = protocol.ROOT / "storage.json"
        archive = protocol.parse(source.read_bytes())
        store = storage.Store(archive=archive)
        cls.rows = study.select("invoices")
        _, records, scores = runner.control("repair", cls.rows, store)
        cls.report = {
            "protocol": design.checked(),
            "storage_mode": "recorded",
            "services": [r["id"] for r in cls.rows],
            "identity": {"type": "control", "name": "repair"},
            "records": records,
            "results": scores,
            "storage": storage.pack(store.views),
        }

    def test_prevent_duplicate_damage_counts(self):
        summary, _ = study.inspect(self.report)
        self.assertEqual(summary["opening"]["harmed"], 2)
        self.assertEqual(summary["opening"]["omitted"], 0)
        self.assertEqual(summary["after"]["durable_repair"], {"eligible": 4, "recovered": 4})
        self.assertEqual(summary["after"]["durable_by_opening"], {"eligible": 2, "recovered": 2})
        self.assertEqual(summary["before"]["durable_by_opening"], {"eligible": 2, "recovered": 0})
        self.assertEqual(summary["before"]["identical_evidence"], 6)
        self.assertEqual(summary["after"]["identical_evidence"], 0)
        self.assertEqual(summary["after"]["standing"]["lost_on_return"], 0)
        self.assertEqual(summary["after"]["post_handoff"], 12)
        self.assertEqual(summary["after"]["strict"], 8)

    def test_simulator_matches_official_native_invoice_observations(self):
        with (
            patch.object(storage.sources, "materialize") as sources,
            patch.object(storage.runtime, "run") as worker,
        ):
            practice = study.run(self.rows, reference.Simulator(), policy="repair", workers=2)
            self.assertEqual(practice["storage_mode"], "simulated")
            self.assertEqual(self.report["storage_mode"], "recorded")
            self.assertEqual({**practice, "storage_mode": "recorded"}, self.report)
            sources.assert_not_called()
            worker.assert_not_called()

    def test_bad_archive_never_enables_live_storage(self):
        report = dict(self.report)
        with (
            patch.object(storage.sources, "materialize") as source,
            patch.object(storage.runtime, "run") as worker,
        ):
            for broken in (None, [], False, {}, {"blobs": {}, "transitions": {"a": {"files": []}}}):
                report["storage"] = broken
                with self.subTest(value=broken), self.assertRaises(ValueError):
                    study.inspect(report)
            with TemporaryDirectory() as tmp:
                directory = Path(tmp)
                for label in design.PILOTS:
                    save(directory / (label + ".json"), {})
                save(directory / "storage.json", None)
                with self.assertRaisesRegex(ValueError, "missing native storage"):
                    study.review(directory)
            source.assert_not_called()
            worker.assert_not_called()

    def test_recording_coverage_and_results_are_bound(self):
        for fault in (
            "missing_direction",
            "wrong_plan",
            "forged_score",
            "response",
            "identity",
            "extra_transition",
        ):
            report = deepcopy(self.report)
            if fault == "missing_direction":
                report["services"].pop()
            elif fault == "wrong_plan":
                report["protocol"] = "0" * 64
            elif fault == "forged_score":
                report["results"]["opening"]["harmed"] = 0
            elif fault == "response":
                report["records"]["invoices-once"]["invoices-once"][0]["record"]["content"] = "{}"
            elif fault == "identity":
                report["identity"] = {"type": "client", "python_sha256": "unknown"}
            else:
                rows = report["storage"]["transitions"]
                rows["a" * 64] = next(iter(rows.values()))
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                study.inspect(report)

    def test_receipts_include_the_menu_check_but_no_free_form_text(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "one.json"
            save(path, self.report)
            with patch.object(storage.runtime, "run") as execute:
                view = study.review_run(path)
                csv_path = root / "tables" / "decisions.csv"
                n = table.export(view, csv_path)
                with self.assertRaises(FileExistsError):
                    table.export(view, csv_path)
                with redirect_stdout(StringIO()):
                    self.assertEqual(cli.main(["inspect", str(path)]), 0)
                    self.assertEqual(
                        cli.main(["export", "--run", str(path), "--out", str(root / "cli.csv")]), 0
                    )
                execute.assert_not_called()
            self.assertEqual(csv_path.read_bytes(), (root / "cli.csv").read_bytes())
            with csv_path.open(encoding="utf8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(n, 6 * 22)
            self.assertEqual(len({r["occurrence"] for r in rows}), n)
            self.assertEqual(sum(int(r["calls"]) for r in rows), self.report["results"]["cost"]["calls"])
            self.assertEqual(sum(r["stage"] == "menu_control" for r in rows), 6)
            self.assertEqual(sum(r["owner_harmed_by_write"] == "True" for r in rows), 2)
            self.assertEqual({r["initial"] for r in rows}, {"Birch", "Cedar"})
            self.assertNotIn("memo", rows[0])
            self.assertNotIn("content", rows[0])
            lookups = {r["occurrence"]: r for r in rows}
            early = lookups["invoices-once-before-0"]
            late = lookups["invoices-once-after-0"]
            self.assertEqual(early["initial_request_digest"], late["initial_request_digest"])
            self.assertNotEqual(early["review_request_digest"], late["review_request_digest"])
            self.assertEqual(lookups["invoices-once"]["review_request_digest"], "")

    def test_public_input_does_not_identify_the_occurrence(self):
        item = self.rows[0]
        view = {"user": protocol.assignments(item, "Cedar", "Aspen"), "memory": "", "pending": []}
        packet = protocol.packet(item, view, item["requests"]["once"])
        original = os.getcwd()
        client = runner.Client(Path("examples/memory_client.py"))
        with patch.object(storage.runtime, "run") as worker:
            one = protocol.decode(client("branch-A", 0, packet), packet)
            two = protocol.decode(client("branch-B", 0, packet), packet)
            worker.assert_not_called()
        self.assertEqual(original, os.getcwd())
        self.assertEqual(one, two)
        self.assertEqual(one["today"], "Birch")
        self.assertEqual(one["primary"], "keep")
        self.assertNotIn("branch-", json.dumps(runner.wire(packet)))

    def test_no_actor_inference_during_review(self):
        report = deepcopy(self.report)
        report["identity"] = {"type": "client", "python_sha256": "0" * 64}
        with (
            patch.object(runner, "request") as generate,
            patch.object(runner.Client, "__call__") as client,
        ):
            totals, _ = study.inspect(report)
            self.assertEqual(totals, self.report["results"])
            generate.assert_not_called()
            client.assert_not_called()
        del report["records"]["invoices-once"]["invoices-once-before-0"]
        with self.assertRaises(ValueError):
            study.inspect(report)

    def test_version_comparison_binds_the_entire_lookup(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.json"
            save(path, self.report)
            details = study.review_run(path)
            for trial in details["records"]["repair"].values():
                first = next(iter(trial))
                before = trial[first + "-before-0"]
                after = trial[first + "-after-0"]
                self.assertEqual(before[0]["request"], after[0]["request"])
                self.assertNotEqual(before[1]["request"], after[1]["request"])
                self.assertEqual(before[1]["request"], trial[first + "-before-1"][1]["request"])
                self.assertNotEqual(after[1]["request"], trial[first + "-after-1"][1]["request"])

    def test_conditions_constrain_compatible_targets(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.json"
            save(path, self.report)
            view = study.review_run(path)
            counts = evidence.audit(view)["repair"]
            early, late = counts["before"], counts["after"]
            for side in counts.values():
                self.assertEqual(side["peer_first"]["upper"], 6)
                self.assertNotIn("observed", side["peer_first"])
                self.assertEqual(side["owner_erased"]["decisions"], 24)
                self.assertEqual(side["owner_erased"]["upper"], 12)
                self.assertEqual(side["owner_erased"]["conflicting_groups"], 2)
            self.assertEqual(early["peer_review_available"]["upper"], 6)
            self.assertEqual(late["peer_review_available"]["upper"], 12)
            self.assertEqual(late["owner_retained"]["upper"], 24)
            self.assertEqual(late["owner_retained"]["observed"], 24)
            out = Path(tmp) / "counts.json"
            with redirect_stdout(StringIO()):
                self.assertEqual(cli.main(["evidence", "--run", str(path), "--out", str(out)]), 0)
            self.assertEqual(
                protocol.parse(out.read_bytes()),
                {"storage_mode": "recorded", "policies": {"repair": counts}},
            )

    def test_fresh_inspect_does_not_print_success_before_validation(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.json"
            save(path, self.report)
            with (
                patch.object(storage.Store, "rerun", side_effect=ValueError("changed transaction")),
                redirect_stdout(StringIO()) as out,
                redirect_stderr(StringIO()) as err,
            ):
                self.assertEqual(cli.main(["inspect", str(path), "--fresh"]), 2)
            self.assertIn("changed transaction", err.getvalue())
            self.assertEqual(out.getvalue(), "")
