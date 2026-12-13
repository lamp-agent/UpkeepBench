"""Verify replay evidence, provenance and the reserve commitment without launching a model."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.verify_reserve import commit
from upkeepbench.watch import study
from upkeepbench.watch.evidence import Recorded, Recorder
from upkeepbench.watch.protocol import receipt
from upkeepbench.watch.collect import validate


STUDY = Path(__file__).resolve().parents[1] / "studies" / "watch-v0.5"


class EvidenceTests(TestCase):
    def test_all_observations_and_outcomes_are_reconstructible(self):
        with patch("subprocess.run", side_effect=AssertionError("no code execution")):
            result = study.check(STUDY)
        self.assertEqual(len(result["rows"]), 48)
        self.assertEqual(result["totals"]["reference"]["strict"], 32)
        self.assertEqual(result["totals"]["whole"]["strict"], 24)
        self.assertEqual(result["totals"]["hold"]["strict"], 0)
        for row in result["rows"]:
            self.assertEqual(len(row["profiles"]), 2)
            self.assertEqual(len(row["paths"]), 4)
            if row["clean"]:
                self.assertTrue(row["masked_identical"])

    def test_model_identity_and_decision_order(self):
        ids = study.validate_design(STUDY)
        record = study.read(STUDY / "granite.json")
        self.assertEqual(len(record["logs"]), 8)
        for name in ("coder", "large"):
            with self.assertRaises(ValueError):
                study.verify_archive(record, ids[name])
        for key, value in (("slots", 2), ("context", 2048), ("seed", 911), ("server", "wrong")):
            invalid = deepcopy(record)
            invalid["identity"][key] = value
            with self.assertRaises(ValueError):
                study.verify_archive(invalid, ids["granite"])
        record["logs"]["routes"].reverse()
        with self.assertRaises(ValueError):
            study.verify_archive(record, ids["granite"])

    def test_bad_usage(self):
        record = dict(content="{}", finish="stop",
                      usage=dict(prompt_tokens=1, completion_tokens=2, elapsed_ms=3))
        validate(record)
        for value in (-1, True, "2", 1025):
            bad = deepcopy(record)
            bad["usage"]["completion_tokens"] = value
            with self.assertRaises(ValueError):
                validate(bad)

    def test_normalized_outputs_are_keyed_by_installation_and_inputs(self):
        args = ("sheets", True, {"skill.py": "a"}, [{"id": 1}, {"id": 2}])
        rows = [{"value": 42}, {"error": "skill failed", "detail": "first line\ncode at 0x12aB"}]
        rec = Recorder(lambda *args: rows)
        result = rec(*args)
        self.assertEqual(receipt(result[1]), receipt(rows[1]))
        self.assertNotIn("first line", result[1]["detail"])
        self.assertNotIn("0x12", result[1]["detail"])
        reader = Recorded(rec.export())
        with self.assertRaises(ValueError):
            reader.finish()
        for change in (("routes", *args[1:]), (args[0], False, *args[2:]),
                       (*args[:2], {"skill.py": "b"}, args[3]), (*args[:3], args[3][::-1])):
            with self.assertRaises(ValueError):
                reader(*change)
        self.assertEqual(reader(*args), result)
        reader.finish()
        rows[0] = {"value": 17}
        with self.assertRaises(RuntimeError):
            rec(*args)

    def test_reserve_binds_code_docs_and_checks_without_importing_them(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("lock.json", "reserve.py", "audit.json", "controls.json", "nonce.txt"):
                (root / name).write_bytes(b"never execute\n")
            for i in range(1, 5):
                for ext in ("py", "md"):
                    (root / f"h{i}.{ext}").write_bytes(b"raise AssertionError()\n")
            before = commit(root)
            (root / "h4.py").write_bytes(b"raise AssertionError()\r\n")
            self.assertEqual(before, commit(root))
            (root / "h4.py").write_bytes(b"changed")
            self.assertNotEqual(before, commit(root))
