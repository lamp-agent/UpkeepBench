"""Hermes transcript, source and filesystem checks with standard-library fixtures."""

from __future__ import annotations

import io
import os
import sqlite3
import tarfile
from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical
from upkeepbench.native.hermes import __main__ as cli
from upkeepbench.native.hermes import assets, evidence, runtime, study, worker
from upkeepbench.native.nanobot import contract, panel, providers
from upkeepbench.native.nanobot import study as nanobot


@contextmanager
def synthetic_directory():
    old = Path.cwd()
    with TemporaryDirectory() as folder:
        try:
            os.chdir(folder)
            yield Path.cwd()
        finally:
            os.chdir(old)


class Tools(TestCase):
    def test_file_backend_executes_only_the_fixed_invoice_operations(self):
        with synthetic_directory() as work:
            backend = worker.FilingEnvironment()

            def execute(command, **kw):
                return backend.execute(command, cwd=str(work), **kw)["output"]

            execute("mkdir -p 'Birch'")
            execute("cat > 'Birch/printer.txt'", stdin_data="printer")
            self.assertEqual((work / "Birch/printer.txt").read_bytes(), b"printer")
            self.assertEqual(execute("wc -c < 'Birch/printer.txt' 2>/dev/null"), "7")
            execute("cat > 'routes.json'", stdin_data=canonical(contract.routes("Birch", "Willow")))
            self.assertIn("Willow", execute("sed -n '1,500p' 'routes.json'"))
            self.assertEqual(execute("wc -l < 'routes.json'"), "0")
            with self.assertRaises(ValueError):
                execute("cat > 'outside.txt'", stdin_data="unused")
            with self.assertRaises(ValueError):
                backend.execute("mkdir -p 'Cedar'", cwd=str(work.parent))
            self.assertFalse((work / "outside.txt").exists())

    def test_repeated_read_is_reused_only_until_a_route_write(self):
        files = {contract.ROUTES: canonical(contract.routes("Cedar", "Maple"))}
        steps = []
        for choice in (
            {"action": "read"},
            {"action": "read"},
            {"action": "set", **contract.routes("Birch", "Willow")},
            {"action": "read"},
        ):
            steps.append({"choice": choice, "result": contract.apply(files, choice)})
        receipts, ops = evidence.effects(steps)
        self.assertTrue(receipts[1]["dedup"])
        self.assertEqual(ops.count(["read", contract.ROUTES]), 2)
        self.assertIn("Birch", receipts[-1]["content"])
        self.assertNotIn("force", evidence.tool(steps[0]["choice"])["arguments"])
        steps[1]["result"] = steps[-1]["result"]
        with self.assertRaises(ValueError):
            evidence.effects(steps)

    def test_worker_environment_and_source_preflight(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            synthetic = {"FILING_SENTINEL": "private", "HOME": "ignored", "SYSTEMROOT": str(path)}
            with patch.object(os, "environ", synthetic):
                env = runtime._environment(path / "home", path / "work")
            self.assertNotIn("FILING_SENTINEL", env)
            self.assertEqual(env["HOME"], env["HERMES_HOME"])
            self.assertNotEqual(env["HOME"], str(Path("ignored")))
            fake = path / "archive"
            fake.write_bytes(b"unrecognized archive")
            with patch("urllib.request.urlopen", side_effect=AssertionError):
                with self.assertRaises(tarfile.TarError):
                    assets.prepare(fake)

    def test_rejected_download_is_not_installed_into_the_cache(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "download.tar.gz"
            response = io.BytesIO(b"not an archive")
            response.geturl = lambda: assets.URL
            with (
                patch("urllib.request.urlopen", return_value=response),
                self.assertRaises(tarfile.TarError),
            ):
                assets.prepare(target)
            self.assertFalse(target.exists())

    def test_staging_checks_the_revision_and_only_materializes_pinned_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "sources.txt").write_text("run_agent.py\n", encoding="utf8")
            body = b"# test fixture\n"
            expected = hash_value({"run_agent.py": sha256(body).hexdigest()})
            archive = root / "source.tar.gz"
            with tarfile.open(archive, mode="w:gz", pax_headers={"comment": assets.COMMIT}) as tar:
                for name in ("run_agent.py", "other.py"):
                    info = tarfile.TarInfo(f"hermes-agent-{assets.COMMIT}/{name}")
                    info.size = len(body)
                    tar.addfile(info, io.BytesIO(body))
            with patch.object(assets, "ROOT", root), patch.object(assets, "SOURCE", expected):
                assets.stage(root, archive)
                self.assertEqual((root / "source/run_agent.py").read_bytes(), body)
                self.assertFalse((root / "source/other.py").exists())
                with (
                    patch.object(assets, "COMMIT", "f" * 40),
                    self.assertRaisesRegex(ValueError, "revision"),
                ):
                    assets._sources(archive)
                with (
                    patch.object(assets, "SOURCE", "a" * 64),
                    self.assertRaisesRegex(ValueError, "changed"),
                ):
                    assets._sources(archive)

    def test_disk_reader_detects_unaccounted_sqlite_changes(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / "home").mkdir()
            (root / "workspace").mkdir()
            db_path = root / "home/state.db"
            prior = [("orders", "File it.", {"tools": []})]
            with closing(sqlite3.connect(db_path)) as db:
                db.executescript("""
                    CREATE TABLE sessions(id, model, source, message_count);
                    INSERT INTO sessions VALUES('orders', 'filing', 'cli', 2);
                    CREATE TABLE messages(id, session_id, role, content, tool_call_id, tool_calls, tool_name);
                    INSERT INTO messages VALUES(1, 'orders', 'user', 'File it.', NULL, NULL, NULL);
                    INSERT INTO messages VALUES(2, 'orders', 'assistant', 'Done.', NULL, NULL, NULL);
                """)
            state = runtime._disk(root, {}, prior)
            self.assertEqual(state["sqlite"]["orders"]["messages"], 2)
            with closing(sqlite3.connect(db_path)) as db:
                db.execute("UPDATE messages SET content = 'Different request' WHERE id=1")
                db.commit()
            with self.assertRaisesRegex(ValueError, "transcript"):
                runtime._disk(root, {}, prior)


class Controls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = study.review()
        cls.other = nanobot.review()

    def test_both_frameworks_receive_the_same_decisions_and_service_outcomes(self):
        for name in providers.CONTROLS:
            with self.subTest(control=name):
                hermes, other = self.docs[name], self.other[name]
                for field in ("turns", "openings", "paths", "counts"):
                    self.assertEqual(canonical(hermes[field]), canonical(other[field]))
                self.assertEqual(len(hermes["observations"]), 10)
                self.assertNotEqual(hermes["protocol"], other["protocol"])
                self.assertIsNone(hermes["replay"])
        self.assertEqual([self.docs[k]["counts"]["passed"] for k in providers.CONTROLS], [4, 1, 0])

    def test_reopening_restores_the_original_chat_and_fresh_keeps_it_separate(self):
        for doc in self.docs.values():
            records = doc["observations"]
            for scope in panel.OPENINGS:
                opening = records[scope]["sqlite"]["orders"]
                for branch in panel.BRANCHES:
                    prefix = f"{scope}/{branch}/"
                    resume = records[prefix + "resume"]
                    fresh = records[prefix + "fresh"]
                    self.assertEqual(resume["restored_sha256"], opening["sha256"])
                    self.assertEqual(fresh["restored_sha256"], hash_value([]))
                    self.assertEqual(fresh["sqlite"]["orders"], resume["sqlite"]["orders"])
                    self.assertEqual(set(fresh["sqlite"]), {"orders", "next"})
                    self.assertIn("Willow", resume["receipts"][0]["content"])
                    self.assertTrue(fresh["operations"])

    def test_changed_operations_sessions_scores_or_runtime_are_rejected(self):
        base = ("observations", "once")
        for route, replacement in (
            ((*base, "completions"), 1),
            ((*base, "operations", 0, 1), "changed"),
            ((*base, "receipts", 0, "content"), "wrong"),
            ((*base, "restored_sha256"), "x"),
            ((*base, "sqlite", "orders", "messages"), 0),
            ((*base, "files_sha256"), "x"),
            (("runtime", "versions", "openai"), "0"),
            (("turns", "once", "files", "routes.json"), "{}"),
            (("turns", "once", "calls", 0, "request"), "changed"),
            (("counts", "passed"), True),
            (("replay",), {}),
        ):
            with self.subTest(route=route):
                doc = deepcopy(self.docs["scripted"])
                record = doc
                for key in route[:-1]:
                    record = record[key]
                record[route[-1]] = replacement
                with self.assertRaises(ValueError):
                    study.inspect(doc)

    def test_replay_checks_the_original_model_report_and_its_digest(self):
        # In-memory protocol fixture to exercise accounting without invoking any model.
        report = deepcopy(self.other["scripted"])
        report["provider"] = {"name": "local", "weights_sha256": "a" * 64, "server": "fixture"}
        for turn in report["turns"].values():
            for call in turn["calls"]:
                call["record"]["usage"].update(prompt_tokens=1, completion_tokens=1)
        for field in ("prompt_tokens", "completion_tokens"):
            report["counts"][field] = report["counts"]["provider_calls"]
        doc = deepcopy(self.docs["scripted"])
        doc.update({k: report[k] for k in ("turns", "provider", "counts")})
        doc["replay"] = study._source(report)
        self.assertEqual(study.inspect(doc), report["counts"])
        doc["replay"]["sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            study.inspect(doc)
        with self.assertRaises(ValueError):
            study._source(self.other["scripted"])
        with self.assertRaises(ValueError):
            study.collect(python="unused", provider="local")
        with self.assertRaises(ValueError):
            study.collect(python="unused", provider="scripted", replay=report)

    def test_default_cli_uses_no_network_or_native_processes(self):
        out = io.StringIO()
        with (
            patch("subprocess.Popen", side_effect=AssertionError),
            patch("urllib.request.urlopen", side_effect=AssertionError),
            redirect_stdout(out),
            redirect_stderr(out),
        ):
            self.assertEqual(cli.main(["plan"]), 0)
            self.assertEqual(cli.main(["check", "--paths"]), 0)
            self.assertEqual(cli.main(["check", "--fresh"]), 2)
            self.assertEqual(cli.main(["check", "--python", "unused"]), 2)
        self.assertIn("complete paths 4/4", out.getvalue())
        self.assertIn("overwrote Jules", out.getvalue())
