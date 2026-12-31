"""No test receipt can authorize a release. These tests exercise wiring on temporary files."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from upkeepbench import __version__
from upkeepbench.intake.receipts import RECEIPT
from upkeepbench.lab.catalog import hash_value
from upkeepbench.release import inventory, readiness
from upkeepbench.release.__main__ import main


def manifest(candidates=0):
    return {
        "schema": RECEIPT,
        "sha256": "a" * 64,
        "splits": {
            "development": {"groups": 1, "cases": 2},
            "candidate": {"groups": candidates, "cases": candidates},
            "blocked": {"groups": 0, "cases": 0},
        },
    }


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf8")


class LockTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        package = self.package = root / "upkeepbench"
        (package / "release").mkdir(parents=True)
        for key in inventory.TOP:
            (root / key).write_text(f'version = "{__version__}"\n', encoding="utf8")
        for folder in inventory.PUBLIC_ROOTS:
            (root / folder).mkdir()
        (root / "docs" / "readme.md").write_bytes(b"public\n")
        (package / "__init__.py").write_bytes(
            f'__version__ = "{__version__}"\n'.encode()
        )
        (package / "scorer.py").write_bytes(b"score = 1\n")
        self.lock = inventory.propose(root)
        write(package / inventory.LOCKNAME, self.lock)
        stack.enter_context(patch.object(inventory, "PACKAGE", package))
        stack.enter_context(
            patch.object(inventory, "LOCK", package / inventory.LOCKNAME)
        )

    def test_lock_excludes_itself_and_normalizes_checkout_line_endings(self):
        self.assertEqual(self.lock, inventory.propose(self.root))
        self.assertEqual(inventory.current_protocol(), self.lock["protocol_id"])
        (self.package / "scorer.py").write_bytes(b"score = 1\r\n")
        self.assertTrue(inventory.check(source=self.root)["source_checked"])
        self.assertFalse(inventory.check()["source_checked"])

    def test_unregistered_executable_rejected_without_name_in_error(self):
        (self.package / "private-client.py").write_text("# local")
        with self.assertRaisesRegex(ValueError, "1 extra") as error:
            inventory.check()
        self.assertNotIn("private-client", str(error.exception))

    def test_document_drift_changes_distribution_but_not_evaluation(self):
        (self.root / "docs" / "readme.md").write_text("different")
        proposal = inventory.propose(self.root)
        self.assertEqual(proposal["protocol_id"], self.lock["protocol_id"])
        self.assertNotEqual(proposal["release_id"], self.lock["release_id"])
        self.assertTrue(inventory.check())
        with self.assertRaisesRegex(ValueError, "public files"):
            inventory.check(source=self.root)
        (self.package / "scorer.py").write_bytes(b"score = 2\n")
        changed = inventory.propose(self.root)
        self.assertNotEqual(changed["protocol_id"], proposal["protocol_id"])
        with self.assertRaisesRegex(ValueError, "installed package"):
            inventory.check()

    def test_invalid_lock_refused(self):
        self.lock["package"]["scorer.py"] = "e" * 64
        write(self.package / inventory.LOCKNAME, self.lock)
        with self.assertRaisesRegex(ValueError, "different or invalid"):
            inventory.check()

    def test_untrusted_names_and_json_fail_without_echoing_input(self):
        f = self.package / inventory.LOCKNAME
        f.write_bytes(b'{"private": 1, "private": 2}')
        with self.assertRaisesRegex(ValueError, "invalid inventory JSON") as err:
            inventory.check()
        self.assertNotIn("private", str(err.exception))
        self.lock["public"]["private-name.md"] = "b" * 64
        self.lock["release_id"] = hash_value(
            {key: val for key, val in self.lock.items() if key != "release_id"}
        )
        write(f, self.lock)
        with self.assertRaisesRegex(ValueError, "1 missing") as err:
            inventory.check(source=self.root)
        self.assertNotIn("private-name", str(err.exception))

    def test_real_public_rehearsal_is_recognized_and_remains_pending(self):
        from upkeepbench.blind.__main__ import rehearse

        source = Path(__file__).resolve().parents[1] / "examples" / "contributions"
        out = self.root / "example"
        rehearse(source, out)
        packet = self.root / "packet"
        packet.mkdir()
        for raw, target in (
            ("intake", "inventory"),
            ("plan", "plan"),
            ("summary", "evaluation"),
        ):
            (packet / (target + ".json")).write_bytes(
                (out / (raw + ".json")).read_bytes()
            )
        report = readiness.assess(source=self.root, packet=packet)
        self.assertEqual(report["checks"]["unseen_evaluation"], "rehearsal_only")
        self.assertFalse(report["packet_complete"])
        self.assertIn("unseen_evaluation", report["pending"])

    def test_public_source_alone_never_closes_external_checks(self):
        result = readiness.assess(source=self.root)
        self.assertFalse(result["packet_complete"])
        self.assertEqual(set(result["pending"]), set(readiness.CHECKS))
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(main(["check", "--source", str(self.root)]), 0)
            self.assertEqual(
                main(["status", "--source", str(self.root), "--require-evidence"]), 1
            )
            self.assertEqual(main(["status", "--packet", str(self.root)]), 2)

    def test_no_private_material_or_extra_receipts(self):
        secret = "case-not-available-to-reviewers"
        packet = self.root / "private"
        packet.mkdir()
        (packet / "opening.json").write_text(secret)
        with self.assertRaisesRegex(ValueError, "unrecognized entry") as issue:
            readiness.assess(source=self.root, packet=packet)
        self.assertNotIn(secret, str(issue.exception))
        self.assertNotIn("opening.json", str(issue.exception))

    def test_receipt_matching_requires_all_three_stages_and_reference_index(self):
        packet = self.root / "test"
        packet.mkdir()
        for entry in ("reproduction", "followup", "forecast", "plan", "evaluation"):
            write(packet / f"{entry}.json", {})
        write(packet / "inventory.json", manifest(1))
        known = inventory.check(source=self.root)
        items = readiness._packet(packet)
        index = {
            "schema": readiness.SCHEMA,
            "protocol_id": known["protocol_id"],
            "release_id": known["release_id"],
            "references": {key: hash_value(key) for key in readiness.REFERENCES},
            "receipts": {k: hash_value(v) for k, v in items.items()},
        }
        reviewed = {
            "cohort_sha256": items["inventory.json"]["sha256"],
            "protocol_id": known["protocol_id"],
            "cases": 1,
            "groups": 1,
            "mode": "candidate",
        }
        paired = {
            "kind": "followup",
            "protocol_id": known["protocol_id"],
            "benchmark_version": __version__,
            "endpoints": {"any": {"paired": 1}},
        }
        with (
            patch.object(
                readiness.reproduction,
                "verify",
                return_value={
                    "package_version": __version__,
                    "experiment": {"protocol_id": known["protocol_id"]},
                },
            ),
            patch("upkeepbench.blind.check_pair", return_value=reviewed),
            patch("upkeepbench.validation.check_summary", return_value=paired),
        ):
            self.assertEqual(
                readiness.assess(source=self.root, packet=packet)["pending"],
                ["documentation"],
            )
            refs = self.root / "refs.json"
            write(refs, {"personal": "not a digest"})
            with self.assertRaisesRegex(ValueError, "digests"):
                readiness.index(packet=packet, source=self.root, references=refs)
            write(refs, index["references"])
            paired["kind"] = "constructed"
            with self.assertRaisesRegex(ValueError, "demonstration"):
                readiness.index(packet=packet, source=self.root, references=refs)
            self.assertFalse((packet / "review.json").exists())
            paired["kind"] = "followup"
            # The reviewer replaces their input while the slow checks run.
            replacement = dict(index["references"], outcome_review=hash_value("new"))

            verified = readiness.reproduction.verify.return_value

            def replace_references(*args, **kwargs):
                write(refs, replacement)
                return verified

            with (
                patch.object(
                    readiness.reproduction, "verify", side_effect=replace_references
                ),
                self.assertRaisesRegex(ValueError, "references changed"),
            ):
                readiness.index(packet=packet, source=self.root, references=refs)
            self.assertFalse((packet / "review.json").exists())
            write(refs, index["references"])
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(
                        [
                            "index",
                            "--source",
                            str(self.root),
                            "--packet",
                            str(packet),
                            "--references",
                            str(refs),
                        ]
                    ),
                    0,
                )
            self.assertEqual(json.loads((packet / "review.json").read_bytes()), index)
            with self.assertRaisesRegex(ValueError, "six receipts"):
                readiness.index(packet=packet, source=self.root, references=refs)
            complete = readiness.assess(source=self.root, packet=packet)
            self.assertEqual(complete["state"], "human_review_required")
            self.assertNotIn("approved", complete)

            def withdraw(*a, **kw):
                (packet / "followup.json").unlink()
                return verified

            with (
                patch.object(readiness.reproduction, "verify", side_effect=withdraw),
                self.assertRaisesRegex(ValueError, "receipts changed"),
            ):
                readiness.assess(source=self.root, packet=packet)
            self.assertIn(
                "real_followup",
                readiness.assess(source=self.root, packet=packet)["pending"],
            )
            write(packet / "followup.json", {})
            self.assertFalse(readiness.assess(packet=packet)["packet_complete"])
            reviewed["mode"] = "rehearsal"
            self.assertIn(
                "unseen_evaluation",
                readiness.assess(source=self.root, packet=packet)["pending"],
            )
            reviewed["mode"] = "candidate"
            paired["kind"] = "constructed"
            self.assertIn(
                "real_followup",
                readiness.assess(source=self.root, packet=packet)["pending"],
            )
            paired["kind"] = "followup"
            paired["endpoints"]["any"]["paired"] = 0
            self.assertIn(
                "real_followup",
                readiness.assess(source=self.root, packet=packet)["pending"],
            )
            paired["endpoints"]["any"]["paired"] = 1
            paired["protocol_id"] = "c" * 64
            with self.assertRaisesRegex(ValueError, "real_followup"):
                readiness.assess(source=self.root, packet=packet)
            paired["protocol_id"] = known["protocol_id"]
            reviewed["cases"] = 2
            with self.assertRaisesRegex(ValueError, "unseen_evaluation"):
                readiness.assess(source=self.root, packet=packet)
            reviewed["cases"] = 1
            write(packet / "plan.json", {"different": True})
            with self.assertRaisesRegex(ValueError, "documentation"):
                readiness.assess(source=self.root, packet=packet)

    def test_inventory_rules_reject_incoherent_counts(self):
        for counts in (
            {"groups": 2, "cases": 1},
            {"groups": True, "cases": 1},
            {"groups": 0, "cases": 1},
            {"groups": 0, "cases": -1},
        ):
            doc = manifest()
            doc["splits"]["candidate"] = counts
            with self.assertRaises(ValueError):
                readiness._commitment(doc)
        doc = manifest()
        doc["splits"]["blocked"] = {"groups": 1, "cases": 2}
        with self.assertRaises(ValueError):
            readiness._commitment(doc)
