"""Offline checks for the incident archive, source inputs and candidate comparisons."""

import json
import shutil
import subprocess
import unittest
from base64 import b64decode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from upkeepbench.incidents import __main__ as cli
from upkeepbench.incidents import candidate, catalog, runtime, sources, study

NAME = "sdk-batch"
REVISION = "a" * 40


class IncidentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        all_items, cls.design, ledger, cls.results = study.load()
        cls.items = study.select(all_items, [NAME])
        cls.item = cls.items[NAME]
        cls.path = cls.item.spec["files"][0]
        cls.rows = [r for r in ledger["observations"] if r["incident"] == NAME]
        cls.locks = {NAME: cls.design["incidents"][NAME]["files"]}
        cls.panel = study.design(cls.items, cls.locks)

    def test_archive_counts_and_offline_cli(self):
        totals = self.results["totals"]
        self.assertEqual(totals["observations"], 2 * (totals["controls"] + totals["incidents"]))
        for passed, total in (
            ("preserved", "controls"),
            ("corrected", "incidents"),
            ("reproduced", "changes"),
        ):
            self.assertGreater(totals[total], 0)
            self.assertEqual(totals[passed], totals[total])
        with (
            patch.object(runtime, "run") as run,
            patch.object(sources, "_download") as get,
        ):
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(cli.main(["check"]), 0)
            self.assertIn(f"{totals['observations']} observations", out.getvalue())
            run.assert_not_called()
            get.assert_not_called()
        with (
            patch.object(study, "RECEIPT", "0" * 64),
            self.assertRaisesRegex(ValueError, "published evidence"),
        ):
            study.load()

    def test_catalog_rejects_ambiguous_cases(self):
        for error in (
            "no-fault",
            "healthy-fault",
            "unknown",
            "control-fault",
            "same-input",
            "unsafe-path",
        ):
            spec = deepcopy(self.item.spec)
            fault, control = spec["cases"]
            if error == "no-fault":
                del fault["symptom"]
            elif error == "healthy-fault":
                fault["symptom"] = fault["expected"]
            elif error == "unknown":
                fault["symptom"]["missing"] = True
            elif error == "control-fault":
                control["symptom"] = fault["symptom"]
            elif error == "same-input":
                control["input"] = fault["input"]
            else:
                spec["files"] = ["src/../test.py"]
            with self.subTest(error=error), self.assertRaises(ValueError):
                catalog.validate(spec)

    def grade(self, rows):
        return study.score(self.items, self.panel, study.ledger(self.panel, rows))["totals"]

    def test_symptom_requires_exact_old_failure_and_healthy_fix(self):
        self.assertEqual(self.grade(self.rows)["reproduced"], 1)
        for index, field, value in (
            (0, "other_writer_ready", True),  # only half the historical fault
            (
                0,
                "owner_history",
                ["unrelated"],
            ),  # same failing field, different symptom
            (0, "peer_history", []),  # historical fault plus collateral damage
            (1, "other_writer_ready", 1),  # integer 1 is not boolean true
        ):
            rows = deepcopy(self.rows)
            rows[index]["observed"][field] = value
            with self.subTest(index=index, field=field):
                self.assertEqual(self.grade(rows)["corrected"], 0)

    def test_controls_must_preserve_every_field_on_both_sides(self):
        for index in (2, 3):
            for field, value in self.rows[index]["observed"].items():
                rows = deepcopy(self.rows)
                rows[index]["observed"][field] = [] if isinstance(value, list) else not value
                with self.subTest(index=index, field=field):
                    totals = self.grade(rows)
                    self.assertEqual((totals["preserved"], totals["reproduced"]), (0, 0))

    def test_ledger_requires_order_completeness_and_exact_fields(self):
        rows = self.rows
        for bad in (rows[:-1], rows + rows[:1], rows[::-1], [rows[1], *rows[1:]]):
            with self.assertRaises(ValueError):
                self.grade(bad)
        for bad in (
            {"extra": True},
            {"peer_history": [None]},
            {"owner_history": [1.0]},
        ):
            rows = deepcopy(self.rows)
            rows[0]["observed"].update(bad)
            with self.assertRaises(ValueError):
                self.grade(rows)
        rows = deepcopy(self.rows)
        del rows[0]["observed"]["peer_history"]
        with self.assertRaises(ValueError):
            self.grade(rows)

    def test_design_binds_source_inventory_probe_and_worker(self):
        record = study.ledger(self.panel, self.rows)
        for field in ("probe", "worker", "sha256", "bytes", "path"):
            doc = deepcopy(self.panel)
            entry = doc["incidents"][NAME]
            files = entry["files"]["before"]
            if field == "probe":
                entry["probe"] = "a" * 64
            elif field == "worker":
                doc["workers"]["python"]["launcher"] = "b" * 64
            elif field == "path":
                files.clear()
            else:
                files[self.path][field] = True if field == "bytes" else "c" * 64
            with self.subTest(field=field), self.assertRaises(ValueError):
                study.score(self.items, doc, record)

    def test_cached_sources_are_checked_before_replay(self):
        files = {side: {self.path: side.encode()} for side in catalog.SIDES}
        lock = sources.identify(files)
        with TemporaryDirectory() as tmp, patch.object(sources, "_download") as fetch:
            cache = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                sources.materialize(self.item, cache, lock)
            with patch.object(sources, "revision_files", side_effect=list(files.values())):
                sources.import_checkout(self.item, cache, cache, lock)
            self.assertEqual(sources.materialize(self.item, cache, lock), files)
            next(cache.glob("*.source")).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "source mismatch"):
                sources.materialize(self.item, cache, lock)
            fetch.assert_not_called()

    def test_reverse_replay_compares_raw_values_in_archive_order(self):
        files = {side: {self.path: side.encode()} for side in catalog.SIDES}
        record = study.ledger(self.panel, self.rows)
        observed = [deepcopy(row["observed"]) for row in reversed(self.rows)]
        with (
            patch.object(sources, "materialize", return_value=files),
            patch.object(runtime, "run") as run,
        ):
            run.side_effect = observed
            self.assertEqual(
                study.replay(self.items, self.panel, record, Path(), workers=1, reverse=True),
                4,
            )
            self.assertEqual(
                run.call_args_list[0].args,
                (self.item, files["after"], self.item.cases[1]["input"]),
            )
            observed[-1]["owner_history"] = ["different failure"]
            run.side_effect = observed
            with self.assertRaisesRegex(ValueError, f"{NAME}/partial/before"):
                study.replay(self.items, self.panel, record, Path(), workers=1, reverse=True)

    @unittest.skipUnless(shutil.which("git"), "Git required for source checkout")
    def test_git_reads_the_selected_commit_only(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args, data=b""):
                return subprocess.run(
                    ["git", "-C", tmp, *args],
                    input=data,
                    capture_output=True,
                    check=True,
                ).stdout.strip()

            git("init", "--quiet", "--object-format=sha1")
            path = repo / self.path
            path.parent.mkdir(parents=True)
            path.write_bytes(b"original")
            git("add", "--", self.path)
            tree = git("write-tree")
            author = b"Test <test@example.org> 1700000000 +0000\n"
            body = b"tree " + tree + b"\nauthor " + author + b"committer " + author + b"\nfixture\n"
            revision = git("hash-object", "-t", "commit", "-w", "--stdin", data=body).decode()
            path.write_bytes(b"local edit")
            self.assertEqual(
                sources.revision_files(self.item, repo, revision),
                {self.path: b"original"},
            )
            for bad in ("HEAD", revision[:7], tree.decode()):
                with self.assertRaises(ValueError):
                    sources.revision_files(self.item, repo, bad)

    @patch("upkeepbench.incidents.runtime.subprocess.run")
    def test_worker_sees_only_the_probe_stimulus_and_selected_files(self, launch):
        with self.assertRaises(ValueError):
            runtime.run(self.item, {self.path: b"fixture", "extra.py": b"unlisted"}, {})
        launch.assert_not_called()
        launch.return_value = subprocess.CompletedProcess([], 0, stdout=b'{"ok":true}')
        for name in (NAME, "claw-session-sync"):
            item = catalog.read_incident(name)
            files = {key: b"fixture" for key in item.spec["files"]}
            stimulus = item.cases[0]["input"]
            self.assertEqual(runtime.run(item, files, stimulus), {"ok": True})
            cmd = launch.call_args.args[0]
            self.assertIn("--pull=never", cmd)
            for flag, value in (("--network", "none"), ("--cap-drop", "ALL")):
                self.assertEqual(cmd[cmd.index(flag) + 1], value)
            self.assertIn("--read-only", cmd)
            self.assertNotIn("--mount", cmd)
            envelope = json.loads(launch.call_args.kwargs["input"])
            self.assertEqual(set(envelope), {"sources", "probe", "input"})
            self.assertEqual(envelope["probe"], item.probe)
            self.assertEqual(envelope["input"], stimulus)
            self.assertEqual({p: b64decode(v) for p, v in envelope["sources"].items()}, files)

    def evidence(self, side):
        return {
            NAME: {
                "files": deepcopy(self.locks[NAME][side]),
                "conditions": {
                    r["condition"]: {"observed": deepcopy(r["observed"])}
                    for r in self.rows
                    if r["side"] == side
                },
            }
        }

    def test_candidate_distinguishes_historical_and_new_regressions(self):
        for side, code in (("before", 1), ("after", 0)):
            report = candidate.assess(self.items, self.design, self.evidence(side), self.item.spec[side])
            self.assertEqual(candidate.exit_code(report), code)
            self.assertEqual(report["counts"]["historical"], code)
        evidence = self.evidence("before")
        cases = evidence[NAME]["conditions"]
        cases["partial"]["observed"]["peer_history"] = []
        cases["complete"]["observed"]["batch_rejected"] = 0
        report = candidate.assess(self.items, self.design, evidence, REVISION)
        self.assertEqual(report["counts"]["other_mismatch"], 1)
        self.assertEqual(report["counts"]["control_mismatch"], 1)
        with self.assertRaises(ValueError):
            candidate.assess(self.items, self.design, evidence, self.item.spec["after"])
        report["counts"]["healthy"] = 2
        with self.assertRaises(ValueError):
            candidate.validate(self.items, self.design, report)

    def test_missing_files_cannot_be_scored_or_run(self):
        with patch.object(runtime, "run") as run:
            report = candidate.measure(self.items, self.design, {NAME: {}}, REVISION)
            run.assert_not_called()
        self.assertEqual(candidate.exit_code(report), 2)
        self.assertEqual(report["counts"]["incomplete"], 2)
        evidence = report["evidence"]
        evidence[NAME]["conditions"]["partial"] = {"observed": self.item.cases[0]["expected"]}
        with self.assertRaises(ValueError):
            candidate.assess(self.items, self.design, evidence, REVISION)

    def test_cli_reports_incompatible_api_as_incomplete(self):
        error = b"Traceback (most recent call last):\nImportError: private diagnostic"
        result = subprocess.CompletedProcess([], 1, stderr=error)
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(StringIO()) as out,
            redirect_stderr(StringIO()),
        ):
            path = Path(tmp) / "report.json"
            args = [
                "compare",
                "--checkout",
                tmp,
                "--revision",
                REVISION,
                "--id",
                NAME,
                "--out",
                str(path),
            ]
            with (
                patch.object(sources, "revision_files", return_value={self.path: b"fixture"}),
                patch.object(runtime.subprocess, "run", return_value=result),
            ):
                self.assertEqual(cli.main(args), 2)
            report = json.loads(path.read_text(encoding="utf8"))
            self.assertEqual(report["counts"]["incomplete"], 2)
            self.assertNotIn("private diagnostic", json.dumps(report))
            self.assertEqual(cli.main(["inspect", str(path)]), 2)
            self.assertIn("ImportError", out.getvalue())
            with self.assertRaises(FileExistsError):
                study.save(path, {})

    def test_docker_infrastructure_failure_aborts_measurement(self):
        result = subprocess.CompletedProcess([], 125, stderr=b"unavailable")
        with (
            patch.object(runtime.subprocess, "run", return_value=result),
            self.assertRaises(RuntimeError),
        ):
            candidate.measure(self.items, self.design, {NAME: {self.path: b"fixture"}}, REVISION)
