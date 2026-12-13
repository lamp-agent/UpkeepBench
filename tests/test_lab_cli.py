"""Public lab packets, candidate routing and report integrity, without Docker or a model."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from upkeepbench.lab import __main__ as cli
from upkeepbench.lab import catalog, execute, experiment, panel, reports
from upkeepbench.lab.guest import canonical
from upkeepbench.lab.session import MAX_STEPS
from upkeepbench.lab.spec import LAYERS, VARIANTS
from upkeepbench.lab.stress import extend


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def invoke(self, *args):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli.main(list(map(str, args))), 0)
        return json.loads(output.getvalue())


class PacketTests(TempCase):
    def test_export_matches_public_evidence_and_isolates_siblings(self):
        cases = catalog.build(42)
        families = {ep.family for ep in cases.values()}
        for records in (True, False):
            folder = self.root / str(records)
            switches = [] if records else ["--no-records"]
            self.assertEqual(self.invoke("export", folder, *switches), {"jobs": len(cases)})
            self.assertEqual(json.loads((folder / "manifest.json").read_text(encoding="utf-8")), {
                "seed": 42, "split": "all", "records": records,
                "forms": len(VARIANTS), "jobs": len(cases),
            })
            observed = []
            for path in sorted(folder.glob("form-*.jsonl")):
                rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
                keys = [r["id"] for r in rows]
                observed.append(keys)
                self.assertCountEqual([cases[k].family for k in keys], families)
                for row in rows:
                    ep = cases[row["id"]]
                    replay = next(c for c in ep.checks if c.phase == "replay")
                    self.assertEqual(row, {
                        "id": row["id"], "task": ep.task, "receipt": ep.symptom,
                        "request": replay.request,
                        "files": ep.files if records else {k: ep.files[k] for k in LAYERS},
                    })
            self.assertEqual(observed, catalog.forms(cases))
            self.assertCountEqual([k for form in observed for k in form], cases.keys())
            with self.assertRaises(FileExistsError):
                panel.export(folder, 42, "all")

    def test_split_uses_whole_families_and_changes_with_seed(self):
        dev, transfer = (catalog.build(42, split) for split in ("dev", "transfer"))
        self.assertEqual(dev | transfer, catalog.build(42))
        self.assertEqual({c.family for c in transfer.values()}, catalog.TRANSFER)
        self.assertTrue(catalog.TRANSFER.isdisjoint(c.family for c in dev.values()))
        self.assertTrue(dev.keys().isdisjoint(catalog.build(43, "dev")))

    def test_read_submissions_requires_full_coverage_across_files(self):
        a, b = self.root / "a", self.root / "b"
        cases = {"a": None, "b": None}
        a.write_text('\n{"id":"a","actions":[{"op":"hold"}]}\n', encoding="utf-8-sig")
        b.write_text('{"id":"b","actions":[]}', encoding="utf-8")
        self.assertEqual(panel.read_submissions([b, a], cases),
                         {"a": [{"op": "hold"}], "b": []})
        for paths in ([a], [a, b, a], []):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                panel.read_submissions(paths, cases)

    def test_rejects_malformed_and_interactive_submissions(self):
        path = self.root / "answers"
        malformed = [
            '[]', '{"id":"a","actions":[],"passed":true}', '{"id":"x","actions":[]}',
            '{"id":"a","id":"a","actions":[]}', '{"id":"a","actions":[{"op":NaN}]}',
            '{"id":"a","actions":[{"op":"hold","op":"commit"}]}',
        ]
        for actions in (None, {}, [None], [{}], [{"op": "preview"}], [{"op": "read"}],
                        [{"op": "revert"}] * MAX_STEPS + [{"op": "hold"}],
                        [{"op": "write", "file": "skill.py", "text": "x" * 500001}]):
            malformed.append(json.dumps({"id": "a", "actions": actions}))
        for line in malformed:
            path.write_text(line, encoding="utf-8")
            with self.subTest(line=line[:80]), self.assertRaises(ValueError):
                panel.read_submissions([path], {"a": None})


class TrialTests(TempCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {k: c for k, c in catalog.build(42).items() if c.family == "personal_notices"}
        # Match complete installed snapshots and requests to canned outcomes.
        # The diagnostic reference can succeed without starting a Python worker.
        cls.answers = {}
        for ep in extend(cls.cases).values():
            fixed = {k: ep.reference.get(k, ep.files[k]) for k in LAYERS}
            for check in ep.checks:
                cls.answers[canonical([fixed, check.request])] = {"value": check.expected}

    def setUp(self):
        super().setUp()
        for module in (cli, experiment, reports):
            self.enter_patch(module, "build", return_value=self.cases)
        self.host = self.enter_patch(execute, "_one", side_effect=self.outcome)
        self.docker = self.enter_patch(execute, "_container",
                                       side_effect=lambda jobs: [self.outcome(j) for j in jobs])

    def enter_patch(self, module, name, **kwargs):
        mock = patch.object(module, name, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def outcome(self, job):
        return self.answers.get(canonical(job), {"error": "unrecognized fixture"})

    def test_offline_forces_docker_and_keeps_invalid_sessions_in_denominator(self):
        path, report = self.root / "answers", self.root / "score"
        actions = {k: [{"op": "hold"}] for k in self.cases}
        controls = [k for k, c in self.cases.items() if c.variant in ("healthy", "transient")]
        actions[controls[0]] = []
        actions[controls[1]] = [{"op": "hold"}, {"op": "commit"}]
        path.write_text("".join(json.dumps({"id": k, "actions": a}) + "\n"
                                for k, a in actions.items()), encoding="utf-8")
        result = self.invoke("score", path, "--report", report, "--label", "offline-test")
        self.host.assert_not_called()
        self.assertEqual(self.docker.call_count, len(self.cases))
        data = reports.load_checked(report)
        self.assertEqual((data["source"], data["mode"], data["backend"], data["image"]),
                         ("offline", "no_preview", "docker", execute.IMAGE))
        self.assertEqual(result["denominators"]["episodes"], len(actions))
        self.assertCountEqual([r["id"] for r in data["rows"] if not r["ok"]], controls)
        self.assertFalse(any(r["passed"] for r in data["rows"] if not r["ok"]))

    def test_adapter_previews_and_final_evaluations_use_docker(self):
        def adapter(cmd, *, input, **kwargs):
            packet = json.loads(input)
            self.assertFalse({"reference", "checks", "family", "variant", "id"} & packet.keys())
            self.assertEqual(cmd, ["mock-adapter"])
            self.assertEqual(kwargs["timeout"], 7)
            op = "hold" if packet["history"] else "preview"
            return CompletedProcess(cmd, 0, json.dumps({"op": op}).encode())

        report = self.root / "run"
        # Patch this module only. Some platform probes also use subprocess.run.
        with patch.object(experiment, "subprocess") as process:
            run = process.run
            run.side_effect = adapter
            self.invoke("run", "--label", "test-adapter", "--report", report,
                        "--timeout", 7, "--solver", "mock-adapter")
        self.host.assert_not_called()
        self.assertEqual(run.call_count, 2 * len(self.cases))
        self.assertEqual(self.docker.call_count, run.call_count)
        data = reports.load_checked(report)
        self.assertEqual((data["source"], data["backend"]), ("adapter", "docker"))
        self.assertTrue(all(r["previews"] == 1 and r["ok"] for r in data["rows"]))

    def test_experiment_rejects_unlabelled_mixed_or_incomplete_sources(self):
        for args in ({}, {"cmd": ["test"]}, {"submissions": {}, "label": "offline"},
                     {"cmd": ["test"], "policy": "hold"}, {"policy": "unknown"}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                experiment.experiment(seed=42, split="all", workers=1, **args)
        self.host.assert_not_called()
        self.docker.assert_not_called()

    def test_manifest_verify_and_compare_align_despite_reordered_rows(self):
        left, right = self.root / "left", self.root / "right"
        manifest = self.invoke("manifest")
        summary = self.invoke("control", "reference", "--report", left)
        self.host.assert_called()
        self.docker.assert_not_called()
        self.assertEqual(summary["macro"]["durable"], 1)
        self.assertEqual(self.invoke("verify", left), summary)
        data = reports.load_checked(left)
        for field in ("panel_sha256", "checks_sha256", "protocol"):
            self.assertEqual(data[field], manifest[field])
        self.assertEqual(sum(len(r["checks"]) for r in data["rows"]), manifest["checks"])
        other = experiment.experiment(seed=42, split="all", workers=1, policy="hold")
        other["rows"].reverse()
        other["summary"] = data["summary"]
        experiment.save(right, other)
        contrast = self.invoke("compare", left, right)
        self.assertEqual(contrast["delta"]["durable"], 1)
        self.assertEqual([c["policy"] for c in contrast["conditions"]], ["reference", "hold"])
        with self.assertRaises(FileExistsError):
            experiment.save(left, other)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            cli.main(["manifest", "--report", str(left)])
        self.assertEqual(reports.load_checked(left), data)

    def test_standard_and_extended_reports_cannot_be_paired(self):
        a, b = self.root / "standard", self.root / "extended"
        self.invoke("control", "hold", "--report", a)
        self.invoke("control", "hold", "--stress", "--report", b)
        standard, extended = reports.load_checked(a), reports.load_checked(b)
        self.assertEqual(standard["panel_sha256"], extended["panel_sha256"])
        self.assertNotEqual(standard["checks_sha256"], extended["checks_sha256"])
        with self.assertRaisesRegex(ValueError, "different check sets"):
            reports.paired(a, b)

    def test_rejects_incomplete_mislabelled_and_inconsistent_reports(self):
        valid = experiment.experiment(seed=42, split="all", workers=1, policy="reference")
        for label, change in (
            ("protocol", lambda d, r: d.update(protocol="other")),
            ("panel", lambda d, r: d.update(panel_sha256="other")),
            ("checks", lambda d, r: d.update(checks_sha256="other")),
            ("partial", lambda d, r: d["rows"].pop()),
            ("duplicate", lambda d, r: d["rows"].append(r)),
            ("variant", lambda d, r: r.update(variant=d["rows"][1]["variant"])),
            ("history", lambda d, r: r["history"].pop()),
            ("missing probe", lambda d, r: r["checks"].pop()),
            ("wrong answer", lambda d, r: r["checks"][0].update(expected="other")),
            ("wrong result", lambda d, r: r["checks"][0].update(result={"error": "bad"})),
            ("phase", lambda d, r: r.update(future=False)),
        ):
            data = deepcopy(valid)
            change(data, data["rows"][0])
            path = self.root / label
            experiment.save(path, data)
            with self.subTest(label=label), self.assertRaises(ValueError):
                reports.load_checked(path)
