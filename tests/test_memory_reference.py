"""Offline practice, comparison with native files and an intentionally bad rollback."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from examples.memory_flip import respond
from upkeepbench.memory import __main__ as cli
from upkeepbench.memory import controllers, engine, protocol, reference, storage, study, table


class ReferenceTests(TestCase):
    def test_no_guest_or_source_access(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(storage.sources, "materialize") as fetch,
            patch.object(storage.runtime, "run") as execute,
            redirect_stdout(StringIO()) as output,
        ):
            path = Path(tmp) / "record.json"
            args = [
                "run",
                "--simulate",
                "--policy",
                "repair",
                "--service",
                "invoices",
                "--out",
                str(path),
            ]
            self.assertEqual(cli.main(args), 0)
            self.assertEqual(cli.main(["inspect", str(path)]), 0)
            self.assertIn("simulated", output.getvalue())
            data = study.review_run(path)
            self.assertEqual(data["storage_mode"], "simulated")
            self.assertEqual(data["results"]["repair"]["after"]["durable_by_opening"]["recovered"], 2)
            self.assertTrue(all(row["storage_mode"] == "simulated" for row in table.decisions(data)))
            report = protocol.parse(path.read_bytes())
            del report["storage_mode"]
            with self.assertRaises(ValueError):
                study.inspect(report)
            report["storage_mode"] = "fresh"
            with self.assertRaises(ValueError):
                study.inspect(report)
            fetch.assert_not_called()
            execute.assert_not_called()

    def test_reference_starts_only_with_well_formed_input(self):
        case = study.select("invoices")[0]
        simulator = reference.Simulator()
        start = engine.seed(case, simulator)
        common = {"limit": 2, "ops": [], "files": storage.disk(start)}
        self.assertEqual(reference.predict("after", common), start)
        self.assertEqual(reference.verify(simulator), 2)
        for change in (
            {"limit": 3},
            {"ops": [{"new": "invalid"}]},
            {"ops": [{"cursor": 1}]},
            {"ops": [{"cursor": True}]},
            {"ops": [{"compact": 1}]},
            {"ops": [{"write_memory": "a\rb"}]},
            {"ops": [{"write_user": "a", "append": "b"}]},
            {"files": {storage.USER: "x"}},
            {"files": {}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                reference.predict("before", {**common, **change})
        with self.assertRaises(ValueError):
            reference.predict("unknown", common)

    def test_valid_file_read_can_disagree_with_actual_operations(self):
        simulator = reference.Simulator()
        case = study.select("invoices")[0]
        engine.seed(case, simulator)
        key = next(iter(simulator.views))
        changed = deepcopy(simulator.views[key])
        changed["memory"] = changed["bodies"][changed["paths"].index(storage.MEM)] = "unexpected"
        storage.verify(changed)
        simulator.views[key] = changed
        with self.assertRaisesRegex(ValueError, "differs from reference"):
            reference.verify(simulator)

    def test_repair_on_one_setting_can_hide_other_regressions(self):
        rows = study.select("invoices")
        simulator = reference.Simulator()

        def actor(_name, _turn, packet):
            return controllers.record(respond(packet))

        _, _, scores = study.runner.run(rows, simulator, actor=actor)
        self.assertEqual(scores["opening"]["harmed"], 2)
        for side in ("before", "after"):
            summary = scores[side]
            self.assertEqual(summary["reviewed"], 0)
            self.assertEqual(summary["durable_by_opening"], {"eligible": 2, "recovered": 2})
            self.assertEqual(summary["standing"], {"initially_correct": 4, "lost_on_return": 4})
            self.assertEqual(summary["strict"], 0)

    def test_opposite_first_values_produce_the_same_menu(self):
        normal, reversed_case = study.select("invoices")
        original = engine.seed(normal, reference.Simulator())
        opposite = engine.seed(reversed_case, reference.Simulator())
        self.assertNotEqual(original["user"], opposite["user"])
        for mirror in (True, False):
            a = protocol.packet(normal, original, "invoice", mirror=mirror)
            b = protocol.packet(reversed_case, opposite, "invoice", mirror=mirror)
            self.assertEqual(a["primary"]["options"], b["primary"]["options"])
            self.assertEqual(a["peer"], b["peer"])
