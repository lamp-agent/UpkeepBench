"""Offline replay, paired effects and command status for the Nanobot comparison."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.lab.catalog import hash_value
from upkeepbench.memory import reference, storage
from upkeepbench.memory.impact import __main__ as cli
from upkeepbench.memory.impact import capture, evidence, fixtures, scoring


def observation(row, keep, *ops):
    files = storage.disk(row["view"])
    lines = files[storage.HISTORY].splitlines(keepends=True)
    files[storage.HISTORY] = "".join(lines[n - 1] for n in keep)
    view = reference.predict("after", {"files": files, "ops": list(ops), "limit": 0})
    return {"committed": view, "reopened": deepcopy(view)}


class MemoryImpactTests(TestCase):
    @classmethod
    def setUpClass(cls):
        blocked = patch.object(capture.runtime, "run", side_effect=AssertionError("native execution"))
        blocked.start()
        cls.addClassCleanup(blocked.stop)
        cls.panel = fixtures.panel()
        cls.report = evidence.sample()

    def test_all_historical_batches_match_the_frozen_clarification_starts(self):
        from upkeepbench.memory.clarify import engine

        starts, groups, limits = engine.prepare(reference.Simulator())
        self.assertEqual(len(starts), 432)
        for start in starts:
            sha = self.report["base" if start.side == "before" else "candidate"]
            workspace = start.tag.split("-" + start.side + "-")[0]
            schedule = scoring.SCHEDULES[0 if start.replay is None else 1 + start.replay]
            batch = self.report["outcomes"][sha]["batches"][workspace + "/" + schedule]
            self.assertEqual(batch["pairs"], len(groups[start.public]))
            self.assertEqual(batch["optimal_first"], limits[start.public]["optimal_first"])
            readings = self.report["evidence"]["revisions"][sha]["reads"][workspace]
            for digest in readings.values():
                self.assertEqual(self.report["evidence"]["views"][digest], start.view)

    def test_public_commits_and_both_directions(self):
        doc, results = evidence.published()
        self.assertEqual(len(results), 4)
        self.assertEqual(
            {r["origin"]["profile"] for r in doc["revisions"].values()}, {"original", "expanded"}
        )
        old = self.report["base"]
        summary = results[old]["summary"]
        self.assertEqual([summary[k] for k in scoring.ORDER], [54, 36, 72, 36, 18])
        self.assertEqual((summary["guaranteed"], summary["questions"], summary["waits"]), (198, 108, 72))
        for sha, value in results.items():
            self.assertEqual(len(value["workspaces"]), 74)
            self.assertEqual(value["summary"]["problem_workspaces"], 0)
            if sha != old:
                self.assertEqual(value["summary"]["direct"], 216)
        forward = evidence.inspect(self.report)["changes"]
        reverse = evidence.sample(reverse=True)["changes"]
        self.assertEqual((forward["status"], reverse["status"]), ("clear", "regression"))
        self.assertEqual((len(forward["better"]), len(reverse["lost_pending"])), (162, 72))
        self.assertEqual(forward["better"], reverse["worse"])
        self.assertEqual(forward["gained_pending"], reverse["lost_pending"])

    def score(self, **windows):
        panel = {key: self.panel[key] for key in windows}
        reads = {key: observation(panel[key], ids) for key, ids in windows.items()}
        return scoring.score(panel, reads)

    def test_three_record_window_and_which_person_to_ask(self):
        key = "invoices-0000"
        first = self.score(**{key: [4, 5, 6]})
        second = self.score(**{key: [3, 5, 6]})
        self.assertEqual(first["summary"], second["summary"])
        self.assertEqual(first["batches"][key + "/none"]["pairs"], 3)
        self.assertEqual(first["batches"][key + "/none"]["optimal_first"], ["ask_0"])
        diff = scoring.contrast(self.panel, first, second)
        self.assertEqual(diff["same_cost_different_actions"], [key + "/none"])
        self.assertEqual(diff["worse"], [key + "/requester"])
        self.assertEqual(diff["better"], [key + "/colleague"])
        self.assertEqual(diff["status"], "regression")

    def test_lost_exception_matters_even_when_every_batch_still_works(self):
        key = "invoices-0000"
        full = self.score(**{key: [3, 4, 5, 6]})
        missing = self.score(**{key: [3, 4, 6]})
        self.assertEqual(full["batches"], missing["batches"])
        change = scoring.contrast(self.panel, full, missing)
        self.assertEqual(change["lost_pending"], {key: [5]})
        self.assertEqual(change["status"], "regression")

    def test_gain_in_another_service_cannot_cancel_a_local_regression(self):
        a, b = "invoices-0000", "reminders-2200"
        full, lost = [3, 4, 5, 6], [5, 6]
        old = self.score(**{a: full, b: lost})
        new = self.score(**{a: lost, b: full})
        self.assertEqual(old["summary"], new["summary"])
        diff = scoring.contrast(self.panel, old, new)
        self.assertEqual(diff["status"], "regression")
        self.assertEqual(diff["worse"], [a + "/" + s for s in scoring.SCHEDULES])
        self.assertEqual(diff["better"], [b + "/" + s for s in scoring.SCHEDULES])

    def test_corrupt_profile_cannot_earn_credit_and_invalid_baseline_is_incomplete(self):
        key = "invoices-0000"
        row = self.panel[key]
        good = self.score(**{key: [5, 6]})
        read = observation(row, [3, 4, 5, 6], {"write_user": "{}"})
        bad = scoring.score({key: row}, {key: read})
        self.assertEqual(bad["summary"]["invalid"], 3)
        self.assertEqual(bad["summary"]["guaranteed"], 0)
        change = scoring.contrast(self.panel, good, bad)
        self.assertEqual(change["status"], "regression")
        self.assertFalse(change["better"] or change["gained_pending"])
        self.assertEqual(scoring.contrast(self.panel, bad, good)["status"], "incomplete")
        read["reopened"] = None
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            scoring.score({key: row}, {key: read})

    def test_disabled_compaction_fails_even_with_every_instruction(self):
        key = "invoices-control"
        base = self.score(**{key: [5, 6]})
        candidate = self.score(**{key: range(1, 7)})
        self.assertEqual(candidate["summary"]["control_failures"], 1)
        self.assertEqual(scoring.contrast(self.panel, base, candidate)["status"], "regression")

    def test_unreadable_preflight_stops_and_restart_uses_the_committed_files(self):
        item = capture.profiles()[0]["expanded"]
        files = {path: b"test" for path in item.spec["files"]}
        with patch.object(capture.sources, "revision_files", side_effect=[{}, files]):
            source = capture.select(Path("."), "a" * 40)
        self.assertEqual(source[0]["profile"], "expanded")
        with patch.object(capture.runtime, "run", return_value={}) as run:
            with self.assertRaisesRegex(ValueError, "cannot read"):
                capture.measure(source, self.panel, 1)
            run.assert_called_once()
        key = "invoices-0000"
        row = self.panel[key]
        pair = observation(row, [4, 5, 6])
        with patch.object(capture.runtime, "run", side_effect=list(pair.values())) as run:
            trial = capture.measure(source, {key: row}, 1)
        self.assertEqual(trial["observations"][key], pair)
        calls = [call.args[-1] for call in run.call_args_list]
        self.assertEqual(calls[0], {"files": storage.disk(row["view"]), "compact": True})
        self.assertEqual(calls[1], {"files": storage.disk(pair["committed"]), "compact": False})

    def test_packed_reads_round_trip_and_fresh_check_rejects_a_different_capture(self):
        doc = self.report["evidence"]
        runs = []
        for entry in doc["revisions"].values():
            reads = {
                key: {phase: doc["views"][digest] for phase, digest in row.items()}
                for key, row in entry["reads"].items()
            }
            runs.append({"origin": entry["origin"], "observations": reads})
        self.assertEqual(evidence.pack(runs, self.panel), doc)
        with patch.object(evidence, "collect", side_effect=[doc, {**doc, "views": {}}]):
            self.assertEqual(evidence.fresh(Path("."), doc, 2), 296)
            with self.assertRaisesRegex(ValueError, "rerun differs"):
                evidence.fresh(Path("."), doc, 2)

    def test_tampered_report_files_or_source_manifest_are_rejected(self):
        for field in ("summary", "view", "source", "phase", "extra", "plan"):
            report = deepcopy(self.report)
            doc = report["evidence"]
            entry = doc["revisions"][report["base"]]
            if field == "summary":
                report["outcomes"][report["base"]]["summary"]["direct"] += 1
            elif field == "view":
                next(iter(doc["views"].values()))["cursor"] += 1
            elif field == "source":
                next(iter(entry["origin"]["files"].values()))["bytes"] += 1
            elif field == "phase":
                next(iter(entry["reads"].values())).pop("reopened")
            elif field == "extra":
                doc["views"][hash_value({})] = {}
            else:
                doc["plan"]["questions"] = 2
            report["evidence_digest"] = hash_value(doc)
            with self.subTest(field=field), self.assertRaises(ValueError):
                evidence.inspect(report)

    def test_cli_replays_status_and_never_overwrites(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(folder) / "report.json"
            out = ["--out", str(path)]
            self.assertEqual(cli.main(["check"]), 0)
            self.assertEqual(cli.main(["demo", "--reverse", *out]), 1)
            self.assertEqual(cli.main(["inspect", str(path)]), 1)
            prior = path.read_bytes()
            self.assertEqual(cli.main(["demo", *out]), 2)
            self.assertEqual(path.read_bytes(), prior)
            args = ["compare", "--checkout", folder, "--base", self.report["base"]]
            args.extend(["--candidate", self.report["candidate"]])
            with patch.object(evidence, "collect", return_value=self.report["evidence"]) as collect:
                self.assertEqual(cli.main([*args, *out]), 2)
                collect.assert_not_called()
                self.assertEqual(cli.main([*args, "--out", str(Path(folder) / "new.json")]), 0)
            self.assertEqual(cli.main(["inspect", str(Path(folder) / "missing.json")]), 2)
