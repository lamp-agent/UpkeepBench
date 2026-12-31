"""Acceptance checks with live workers, strict public fields and an independent rerun."""

from __future__ import annotations

import json
import subprocess
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from upkeepbench import reproduction as r
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical
from upkeepbench.reproduction import receipt
from upkeepbench.reproduction.__main__ import main


def _reseal(doc):
    doc["receipt_digest"] = hash_value({k: v for k, v in doc.items() if k != "receipt_digest"})
    return doc


def _cli(*args):
    out, err = StringIO(), StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(map(str, args)))
    return code, out.getvalue(), err.getvalue()


class ReproductionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workers = 0

        def observe(argv, **kwargs):
            result = subprocess.run(argv, check=kwargs.pop("check", False), **kwargs)
            if Path(argv[-1]).name == "service.py" and result.returncode == 0:
                cls.workers += 1
            return result

        cls.tag = "a876fb213c07d5bc"
        with patch("upkeepbench.environment.service.subprocess", SimpleNamespace(run=observe)):
            cls.doc = r.run(witness=cls.tag)

    def test_live_pairs_and_recorded_controls_are_distinct(self):
        doc = self.doc
        self.assertEqual(doc["schema"], r.SCHEMA)
        self.assertGreaterEqual(self.workers, 8)
        self.assertNotIn(self.tag, canonical(doc))
        self.assertLess(len(canonical(doc)), 8192)
        rows = doc["results"]
        auto = rows["autonomy"]
        self.assertEqual(auto["passed"], [13, 14])
        self.assertEqual(auto["unchanged_histories"], 13)
        self.assertEqual(auto["day_1"][1], {"Visitor list": 2, "Lamps": 1})
        self.assertEqual(auto["saved"], ["domain", "domain"])
        self.assertEqual(rows["skills"]["peer_failures"], [14, 0])
        self.assertEqual(rows["environment"]["backup_to"], ["desk", "field"])
        self.assertEqual(rows["joint"]["repeated_days"], [36, 43])
        reader_check = rows["joint"]["reader_control"]
        self.assertEqual(reader_check["action_day"], "day-78")
        self.assertEqual(reader_check["both_passed_slots"], 13)
        self.assertEqual(reader_check["first_result_change"], "day-90")
        self.assertEqual(reader_check["classic"], [True, False])
        self.assertEqual(reader_check["scanner"], [True, True])
        self.assertEqual(reader_check["classic_card"][0][1:3], ["Gate, east", "0"])
        self.assertIsNone(reader_check["classic_card"][1])
        self.assertEqual(rows["nanobot"]["level"], "recorded-turn-replay")
        self.assertEqual(rows["nanobot"]["turns"], 30)

    def test_cross_platform_receipt_is_rerun_but_never_rewritten(self):
        original = deepcopy(self.doc)
        original.update(
            runtime={"python": "3.11.7", "os": "macos"}, package_version="0.23.1", witness=None
        )
        _reseal(original)
        with tempfile.TemporaryDirectory() as folder:
            path = r.write(Path(folder) / "external.json", original)
            raw = path.read_bytes()
            with patch.object(receipt, "_execute", wraps=receipt._execute) as execute:
                verified = r.verify(r.read(path))
            execute.assert_called_once()
            self.assertEqual(verified, original)
            self.assertEqual(raw, path.read_bytes())
            with self.assertRaises(FileExistsError):
                r.write(path, self.doc)
            self.assertEqual(_cli("run", "--out", path)[0], 2)
            self.assertEqual(raw, path.read_bytes())

    def test_plan_reveals_expected_values_without_running_or_changing_them(self):
        with patch.object(receipt, "_execute", side_effect=AssertionError):
            code, out, err = _cli("plan")
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out), r.plan())
            expected = r.plan()["expected"]
            expected["joint"]["duplicates"] = [0, 0]
            self.assertEqual(r.plan()["expected"]["joint"]["duplicates"], [4, 0])
            self.assertEqual(r.plan()["experiment"], self.doc["experiment"])

    def test_experiment_is_derived_from_installed_sources_and_excludes_package_version(self):
        fingerprint = self.doc["experiment"]["digest"]
        original = receipt._hash_source

        def changed(path):
            return "0" * 64 if path == "compare/joint.py" else original(path)

        with patch.object(receipt, "__version__", "0.99.1"):
            self.assertEqual(r.plan()["experiment"]["digest"], fingerprint)
        with patch.object(receipt, "_hash_source", side_effect=changed):
            self.assertNotEqual(r.plan()["experiment"]["digest"], fingerprint)
            with self.assertRaisesRegex(r.ReproductionError, "different experiment"):
                r.verify(self.doc)
        self.assertEqual(r.plan()["experiment"]["digest"], fingerprint)

    def test_recomputed_checks_cannot_be_replaced_by_matching_claims(self):
        replacement = deepcopy(r.plan()["expected"]["autonomy"])
        replacement["day_1"][1] = {"dock.example": 3}
        with (
            patch.dict(receipt.COLLECT, {"autonomy": lambda: replacement}),
            self.assertRaisesRegex(r.ReproductionError, "autonomy"),
        ):
            r.verify(self.doc)
        self.assertEqual(self.doc["results"]["autonomy"]["day_1"][1], {"Visitor list": 2, "Lamps": 1})

    def test_new_checksum_does_not_authorize_changed_metadata_criteria_or_extra_fields(self):
        for field, value in (
            ("runtime", {"os": "company.local", "python": "3.12.1"}),
            ("witness", "alice@example.test"),
            ("package_version", "0.1.0+hostname"),
            ("machine", "workstation-name"),
            ("experiment", {**self.doc["experiment"], "sources": "0" * 64}),
            ("results", {**self.doc["results"], "private": {"path": "home"}}),
        ):
            with self.subTest(field=field), self.assertRaises(r.ReproductionError):
                r.verify(_reseal({**self.doc, field: value}))
        modified = deepcopy(self.doc)
        modified["results"]["environment"]["duplicates"] = [True, 0]
        with self.assertRaisesRegex(r.ReproductionError, "environment"):
            r.verify(_reseal(modified))
        with self.assertRaisesRegex(r.ReproductionError, "digest"):
            r.verify({**self.doc, "witness": None})

    def test_cli_omits_private_values_and_rejects_malformed_documents(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "SensitiveAccountName.json"
            for value in ("abcdefab", "987654321", "username@example.org", "../../folder"):
                code, out, err = _cli("run", "--out", path, "--witness", value)
                self.assertNotEqual(code, 0)
                self.assertNotIn(value, out + err)
                self.assertFalse(path.exists())
            for data in (b'{"x":1,"x":2}', b"{", b" " * 65537):
                path.write_bytes(data)
                code, out, err = _cli("verify", path)
                self.assertNotEqual(code, 0)
                self.assertNotIn(path.name, out + err)
                self.assertEqual(path.read_bytes(), data)
