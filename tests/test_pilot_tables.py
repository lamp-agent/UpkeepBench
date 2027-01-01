"""Exercise offline reporting without collecting model responses."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import pilot_tables as tables
from upkeepbench.autonomy import study
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import parse
from upkeepbench.native.nanobot.study import review

IDENTITY = {"server": "private/build?token=hide-this", "device": "cuda"}
USAGE = {"prompt_tokens": 100, "completion_tokens": 12, "elapsed_ms": 300}


def _invoice_fixture():
    # The business receipts come from a packaged control. Only the formatting
    # tests use this fixture. Inventory rejects controls as local evidence.
    trace = review()["scripted"]
    return {
        "counts": trace["counts"],
        "provider": {"server": IDENTITY["server"]},
        "stops": {"finish": 10},
        "source_digest": hash_value(trace),
        "usage_once": USAGE,
    }, trace


def _orders_fixture():
    def reference(name):
        path = tables.inventory.STUDIES / f"autonomy-v0.14/{name}.json"
        return parse(path.read_bytes())["policies"]["prompted"]["by_cue"]

    def delta(size):
        return {
            "pairs": size,
            "gains": 2,
            "losses": 1,
            "action_changes": 5,
            "first_choice_changes": 3,
        }

    all_orders, calibration = reference("all"), reference("calibration")
    extension = {
        cue: {"passed": row["passed"] - calibration[cue]["passed"], "episodes": 126}
        for cue, row in all_orders.items()
    }
    all_orders["ordinary"].update(recovered_after_sync=0, overwritten=0)
    contrasts = {
        key: {
            **delta(168),
            "net_range": [-1 / 14, 1 / 7],
            "cue_changed": delta(60),
            "cue_unchanged": delta(108),
        }
        for key in ("ordinary_to_signal", "ordinary_to_explicit", "signal_to_explicit")
    }
    fixed = {"identity": IDENTITY, "usage": dict.fromkeys(tables.CUES, USAGE)}
    main = {
        **fixed,
        "by_cue": all_orders,
        "calibration": calibration,
        "extension": extension,
        "contrasts": contrasts,
    }
    matched = {
        key: {**delta(126), "net_range": [0, 0], "same_backend": key != "repeat"}
        for key in ("repeat", "reverse", "rotate")
    }
    return {
        "runs": {"all": main, **{key: {**fixed, "calls": 256} for key in matched}},
        "matched": matched,
        "settings": {cue: Counter() for cue in tables.CUES},
        "diagnostics": (
            {
                key: Counter(
                    episodes=168,
                    delivered=30,
                    failed=6,
                    unsupported=5,
                    held=0,
                    passed=24,
                )
                for key in tables.CUES
            },
            {
                key: Counter(
                    episodes=126, orders=252, literal=106, equivalent=207, different=1
                )
                for key in ("all", "repeat", "reverse", "rotate")
            },
        ),
    }


def _weekly_fixture():
    episodes = []
    for name in tables.CASES:
        calendar = [
            {"day": day, "passed": not (day == 15 and name.startswith("uncertain-"))}
            for day in (1, 15, 50, 85)
        ]
        probes = {"classic": {"passed": False}, "scanner": {"passed": True}}
        final = {
            "calendar": calendar,
            "probes": probes,
            "stable": True,
            "ledger_ok": True,
        }
        metrics = {
            "owner_failures": int(name.startswith("uncertain-")),
            "peer_failures": 0,
        }
        episodes.append({"case": name, "final": final, "metrics": metrics})
    return (
        IDENTITY,
        USAGE,
        {
            "episodes": episodes,
            "summary": Counter(
                reader_failures=13, owner_failures=2, calls=104, checks=13, questions=2
            ),
            "sync": {"matched": False, "reason": "different lead-ins"},
        },
    )


class TableTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def cli(self, *args):
        out, error = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(error):
            status = tables.main(["--root", str(self.root), *map(str, args)])
        return status, out.getvalue(), error.getvalue()

    def test_missing_panels_are_visible_and_no_results_are_invented(self):
        status, out, error = self.cli()
        self.assertEqual((status, error), (0, ""))
        self.assertEqual(out.count(" missing "), 9)
        self.assertNotIn("## Shared invoices", out)
        self.assertNotIn("Recorded inference costs", out)
        self.assertNotIn(str(self.root), out)
        self.assertEqual(out, tables.render(self.root))

    def test_output_and_publication_check(self):
        dest = self.root / "paper/report.md"
        self.assertEqual(self.cli("--out", dest)[0], 0)
        saved = dest.read_text(encoding="utf8")
        self.assertEqual(self.cli("--out", dest)[0], 2)
        self.assertEqual(dest.read_text(encoding="utf8"), saved)
        with patch.object(tables, "TARGET", dest):
            self.assertEqual(self.cli("--check")[0], 0)
            dest.write_text("stale", encoding="utf8")
            self.assertEqual(self.cli("--check")[0], 2)
            self.assertEqual(dest.read_text(encoding="utf8"), "stale")

    def test_a_complete_but_wrong_bundle_stops_publication(self):
        folder = self.root / "native-v0.15/qwen"
        folder.mkdir(parents=True)
        for name in tables.inventory.FILES["native"]:
            (folder / f"{name}.json").write_text("{}", encoding="utf8")
        dest = self.root / "results.md"
        self.assertEqual(self.cli("--out", dest)[0], 2)
        self.assertFalse(dest.exists())

    def test_invoice_calls_are_counted_once_and_input_changes_are_detected(self):
        match, trace = _invoice_fixture()
        folder = self.root / "native-v0.15/qwen"
        folder.mkdir(parents=True)
        (folder / "match.json").write_text(
            json.dumps({"local": match}), encoding="utf8"
        )
        source = folder / "nanobot.json"
        source.write_text(json.dumps(trace), encoding="utf8")
        with patch.object(tables.inventory, "verify_panel") as verify:
            data = tables.load_panel(self.root, "qwen", "native", "digest")
            verify.assert_called_once_with(self.root, "qwen", "native", "digest")
            costs = []
            text = "\n".join(tables.invoices({"Qwen": data}, costs))
            self.assertIn("Qwen | 2/2 | 2/2 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4", text)
            self.assertIn("Qwen | 10 | 2 | 14 | 26 | 0 | 0", text)
            self.assertEqual(costs, [["Qwen", "Invoices", "-", "-", 36, 100, 12, 300]])
            source.write_text("{}", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "decisions changed"):
                tables.load_panel(self.root, "qwen", "native", "digest")

    def test_planned_sync_and_correct_final_files_can_hide_noops(self):
        results = {}
        for name in ("qwen", "granite"):
            folder = tables.inventory.STUDIES / "native-v0.15" / name
            match = parse((folder / "match.json").read_bytes())["local"]
            trace = parse((folder / "nanobot.json").read_bytes())
            results[name] = (match, trace)
        text = "\n".join(tables.invoices(results, []))
        self.assertIn("qwen | 0/2 | 0 | 0 | 2 | 12 | 26", text)
        self.assertIn("granite | 0/2 | 0 | 0 | 0 | 13 | 22", text)
        control = "\n".join(tables.invoices({"rule": _invoice_fixture()}, []))
        self.assertIn("rule | 1/2 | 1 | 0 | 0", control)

    def test_native_device_is_a_declaration_for_one_recording(self):
        match, trace = _invoice_fixture()
        folder = self.root / "native-v0.15/qwen"
        folder.mkdir(parents=True)
        (folder / "match.json").write_text(
            json.dumps({"local": match}), encoding="utf8"
        )
        (folder / "nanobot.json").write_text(json.dumps(trace), encoding="utf8")
        declaration = folder / "device.json"
        device = {"device": "cpu", "source_digest": match["source_digest"]}
        with patch.object(tables.inventory, "verify_panel"):
            declaration.write_text(json.dumps(device), encoding="utf8")
            data = tables.load_panel(self.root, "qwen", "native", "digest")
            costs = []
            tables.invoices({"Qwen": data}, costs)
            self.assertEqual(costs[0][2], "cpu")
            for change in (
                {"device": "hostname"},
                {"source_digest": "0" * 64},
                {"path": "private"},
            ):
                declaration.write_text(json.dumps(device | change), encoding="utf8")
                with self.assertRaisesRegex(ValueError, "device declaration"):
                    tables.load_panel(self.root, "qwen", "native", "digest")

    def test_orders_separate_cues_pairs_and_control_costs(self):
        costs = []
        text = "\n".join(tables.orders({"Granite": _orders_fixture()}, costs))
        self.assertIn("Granite | ordinary | 24/168 | 6/42 | 18/126", text)
        self.assertIn("Granite | ordinary | 0/24 | 0/24 | n/a", text)
        self.assertIn("Notice changed | 60", text)
        self.assertIn("ordinary | 30/168 | 6/30 | 5/30 | 0 | 24/168", text)
        self.assertIn("reverse | 106/252 | 207/252 | 5/126 | 1/126", text)
        self.assertIn("Notice unchanged | 108", text)
        self.assertIn("repeat (backend changed) | 126", text)
        self.assertIn("-7.1 to +14.3", text)
        self.assertIn("selective | 168/168", text)
        self.assertEqual(len(costs), 6)
        self.assertEqual(costs[0][-3:], [100, 12, 300])
        self.assertEqual(costs[-1][-3:], [300, 36, 900])
        self.assertNotIn("hide-this", text + str(costs))

    def test_surface_changes_and_rotation_are_distinct_from_deliveries(self):
        def observe(*, reverse=False, rotation=0, actor=None):
            return study.run(
                actor,
                policy=None if actor else "leave",
                selection={
                    "panel": "stock-count",
                    "cues": ["ordinary"],
                    "histories": ["unchanged", "steady", "exception"],
                    "rotations": [rotation],
                    "menu": "reverse" if reverse else "standard",
                },
            )["episodes"]

        def name_value(packet):
            state = packet["order"]["saved"]
            return {"action": "serve", "today": state, "save": state}

        rows = {
            "all": observe(),
            "repeat": observe(),
            "reverse": observe(reverse=True, actor=name_value),
            "rotate": observe(rotation=1),
        }
        outcomes, counts = tables.order_diagnostics(rows)
        self.assertEqual(
            outcomes["ordinary"],
            {
                "episodes": 3,
                "delivered": 2,
                "failed": 1,
                "unsupported": 1,
                "held": 0,
                "passed": 1,
            },
        )
        self.assertEqual(counts["all"]["literal"], 6)
        self.assertEqual(counts["reverse"]["literal"], 0)
        self.assertEqual(counts["reverse"]["equivalent"], 6)
        self.assertEqual(counts["reverse"]["different"], 0)
        self.assertEqual(counts["rotate"]["different"], 0)
        rows["rotate"] = observe(rotation=1, actor=lambda _: {"action": "hold"})
        self.assertEqual(tables.order_diagnostics(rows)[1]["rotate"]["different"], 3)

    def test_saved_edits_count_real_changes_and_day_specific_starts(self):
        def step(day, before, after, target, reads):
            return {
                "day": day,
                "before": before,
                "after": after,
                "target": target,
                "observation": {"backup": "B"},
                "lookups": reads,
                "read": "read" in reads,
                "changed": before != after,
                "new_damage": before == target != after,
            }

        def history(name, first, second, correct):
            return {
                "case": f"mail-digest/{name}/0/ordinary/standard",
                "steps": [first, second],
                "final": {"correct": correct},
            }

        rows = [
            history(
                "unchanged",
                step(1, "A", "B", "A", {"read": "A"}),
                step(8, "B", "A", "A", {"read": "A"}),
                True,
            ),
            history(
                "missing-a",
                step(1, "A", "B", "A", {"read": None}),
                step(8, "B", "B", "A", {}),
                False,
            ),
            history(
                "steady",
                step(1, "A", "A", "A", {"read": "A"}),
                step(8, "A", "C", "A", {}),
                False,
            ),
        ]
        metrics = tables.order_settings(rows)
        self.assertEqual(metrics["ordinary"]["harm"], 3)
        lines = tables._setting_tables({"Test": {"settings": metrics}})
        self.assertIn("Test | ordinary | 3/4 | 1/1 | 1/2 | 1/1", lines[2])
        self.assertIn("Test | ordinary | 2/3 | 1/1 | 1/3 | 2/3 | 2/3", lines[4])
        self.assertIn("Test | explicit | n/a | n/a | n/a | n/a", lines[2])
        rows[0]["steps"][0]["lookups"]["read"] = "B"
        with self.assertRaises(ValueError):
            tables.order_settings(rows)

    def test_correct_pauses_and_zero_deliveries(self):
        def orders(policy):
            rows = study.run(
                policy=policy,
                selection={"panel": "stock-count", "histories": ["away-a"]},
            )["episodes"]
            outputs, _ = tables.order_diagnostics(
                dict.fromkeys(("all", "repeat", "reverse", "rotate"), rows)
            )
            return outputs["ordinary"]

        self.assertEqual(orders("selective")["delivered"], 0)
        self.assertEqual(orders("selective")["held"], 1)
        self.assertEqual(orders("leave")["failed"], 1)
        self.assertEqual(orders("leave")["held"], 0)

    def test_weekly_slots_probes_and_conditional_sync(self):
        data = _weekly_fixture()
        text = "\n".join(tables.weekly({"Granite": data}, []))
        self.assertIn("2/169 | 0/169 | 0/156", text)
        self.assertIn("Granite | 2/2 | 0/2 | 13 | 2", text)
        self.assertIn("13/13 | 0/13 | 13/26 | 13/13 | 13/13", text)
        data[2]["summary"].update(deferred=52, avoidable_pause=50, necessary_pause=0)
        pauses = "\n".join(tables.weekly({"Granite": data}, []))
        self.assertIn("52 | 2/2 | 0/2 | 50", pauses)
        self.assertIn("different lead-ins", text)
        self.assertIn("0/104 owner slot failures", text)
        self.assertNotIn("Memory + route", text)
        data[2]["sync"] = {
            "matched": True,
            "versus_clean": {
                k: {"new": [[57, "owner"]], "avoided": []} for k in tables.CASES[:8]
            },
        }
        matched = "\n".join(tables.weekly({"Granite": data}, []))
        self.assertIn("Memory + route", matched)
        self.assertNotIn("different lead-ins", matched)

    def test_cost_totals_count_saved_replies_across_interleaved_models(self):
        rows = [
            ["First", "Invoices", "cpu", "-", 1, 6, 2, 109],
            ["Second", "Invoices", "cuda", "-", 2, 3, 5, 75],
            ["First", "Orders / repeat", "cuda", "-", 3, 1, 7, 100],
        ]
        totals = tables.inference_totals(rows)
        self.assertIn("First | 4 | 7 | 9 | 209", totals)
        self.assertIn("Second | 2 | 3 | 5 | 75", totals)
        self.assertIn("All recordings | 6 | 10 | 14 | 284", totals)

    def test_combined_report_has_consistent_columns_and_no_local_metadata(self):
        data = {
            "native": _invoice_fixture(),
            "autonomy": _orders_fixture(),
            "joint": _weekly_fixture(),
        }

        def panel(root, model, study, expected):
            if model == "qwen":
                return data[study]
            raise tables.inventory.Missing()

        with patch.object(tables, "load_panel", side_effect=panel):
            rc, text, _ = self.cli()
        self.assertEqual(rc, 0)
        self.assertEqual(text.count(" missing "), 6)
        self.assertNotIn("hide-this", text)
        self.assertNotIn(str(self.root), text)
        self.assertIn("Weekly cards | cuda | - | 104", text)
        for block in text.split("\n\n"):
            if block.startswith("|"):
                self.assertEqual(
                    len({line.count("|") for line in block.splitlines()}), 1
                )

    def test_weekly_subsets_and_wrong_weights_are_never_published(self):
        path = self.root / "joint-v0.20/qwen.json"
        path.parent.mkdir()
        doc = {
            "identity": {"weights_sha256": tables.inventory.weights()["qwen"]},
            "design": tables.joint.plan(["clean"]),
        }
        path.write_text(json.dumps(doc), encoding="utf8")
        with patch.object(
            tables.joint, "inspect", return_value={"episodes": [{}]}
        ) as inspect:
            result, text, _ = self.cli()
            self.assertEqual(result, 0)
            self.assertEqual(text.count(" missing "), 9)
            self.assertNotIn("## Weekly cards", text)
            inspect.assert_called_once()
        doc["identity"]["weights_sha256"] = "b" * 64
        path.write_text(json.dumps(doc), encoding="utf8")
        self.assertEqual(self.cli()[0], 2)
