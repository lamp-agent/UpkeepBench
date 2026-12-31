"""Use only public examples and inert markers to check declarations and group assignment."""

from __future__ import annotations

import hashlib
import json
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench.intake import __main__ as cli
from upkeepbench.intake import commit, fingerprint, inspect, summary, verify
from upkeepbench.intake.manifest import SCHEMA, normalize
from upkeepbench.intake.plan import allocate, eligible
from upkeepbench.intake.receipts import Conflict

EXAMPLE = Path("examples/contributions")


def invoke(*args):
    with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
        status = cli.main([str(value) for value in args])
    return status, stdout.getvalue(), stderr.getvalue()


def marker(key):
    return json.dumps({"test_marker": key}).encode()


def declaration(key, *, development=False):
    """Parser fixtures. No actual assistant tasks, approvals or evaluation runs."""
    digest = hashlib.sha256(marker(key)).hexdigest()
    return {
        "id": key,
        "intent": "development" if development else "candidate",
        "origin": "synthetic",
        "source": "source-" + key,
        "revision": "r1",
        "project": "project-" + key,
        "workflow": "workflow-" + key,
        "change": "change-" + key,
        "owner": "owner-" + key,
        "author_team": "author-" + key,
        "permission": {"scope": "redistribute", "record": "unit-permission"},
        "redaction": {"status": "synthetic", "record": "unit-review"},
        "public": development,
        "debugged": development,
        "material_sha256": digest,
        "reviews": [
            {
                "reviewer": "reviewer-" + n,
                "team": "review-team-" + n,
                "record": "unit-" + key + "-" + n,
                "decision": "accept",
                "material_sha256": digest,
            }
            for n in ("a", "b")
        ],
    }


def inventory(*ids):
    return {
        "schema": SCHEMA,
        "cases": [declaration("base", development=True)] + [declaration(k) for k in ids],
        "links": [],
        "custody": {
            "entrants": ["participant-a", "participant-b"],
            "custodian": "unit-custodian",
            "executor": "unit-executor",
            "mandate": "unit-appointment",
            "development_inventory": "unit-inventory",
        },
    }


def split(doc):
    return allocate(normalize(doc))


class PublicExampleTests(TestCase):
    def test_round_trip_is_public_development_only(self):
        manifest = EXAMPLE / "manifest.json"
        materials = EXAMPLE / "materials"
        args = [manifest, "--materials", materials]
        data, groups = inspect(manifest, materials)
        self.assertEqual(summary(data, groups)["public_cases"], 2)
        self.assertEqual(
            groups, [dict(members=["invoices", "reminders"], split="development", reasons=[])]
        )
        self.assertEqual(invoke("check", *args)[0], 0)
        self.assertEqual(invoke("check", *args, "--require-candidates")[0], 1)
        for row in data["cases"]:
            path = materials / (row["id"] + ".json")
            self.assertEqual(invoke("fingerprint", path)[1].strip(), row["material_sha256"])
        with TemporaryDirectory() as folder:
            opening = Path(folder) / "local" / "opening.json"
            receipt = Path(folder) / "public.json"
            plan = Path(folder) / "local" / "plan.json"
            self.assertEqual(invoke("check", *args, "--local-plan", plan)[0], 0)
            self.assertEqual(json.loads(plan.read_bytes())["groups"], groups)
            args += ["--opening", opening]
            self.assertEqual(invoke("commit", *args, "--out", receipt)[0], 0)
            self.assertEqual(invoke("verify", *args, "--receipt", receipt)[0], 0)
            self.assertEqual(invoke("verify", *args, "--receipt", receipt, "--require-candidates")[0], 1)
            self.assertEqual(invoke("commit", *args, "--out", receipt)[0], 2)

    def test_json_and_source_errors_do_not_echo_input(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "local-identifier.json"
            for text in ('{"unshared": 1,"unshared": 2}', '{"unshared":NaN}', "unshared"):
                path.write_text(text, encoding="utf8")
                status, out, err = invoke("check", path, "--materials", folder)
                self.assertEqual(status, 2)
                self.assertNotIn("unshared", out + err)
                self.assertNotIn(folder, out + err)
            status, _, err = invoke("check", path.with_suffix(".missing"), "--materials", folder)
            self.assertEqual(status, 2)
            self.assertNotIn("local-identifier", err)


class GroupingTests(TestCase):
    def test_transitive_links_cross_multiple_keys_and_preserve_unrelated_group(self):
        doc = inventory("a", "b", "c", "d", "e", "free")
        rows = doc["cases"]
        for i, key in enumerate(("project", "workflow", "change", "owner")):
            rows[i + 1][key] = rows[i][key]
        doc["links"] = [["e", "d"]]
        result = split(doc)
        self.assertEqual(result[0]["members"], ["a", "b", "base", "c", "d", "e"])
        self.assertEqual(result[0]["split"], "blocked")
        self.assertIn("linked_to_development", result[0]["reasons"])
        self.assertEqual(result[1]["split"], "candidate")
        self.assertFalse(eligible(result))
        doc["cases"].reverse()
        doc["links"][0].reverse()
        self.assertEqual(split(doc), result)

    def test_shared_artifacts_sources_authors_and_team_aliases_count(self):
        for field in ("source", "author_team", "material_sha256"):
            doc = inventory("variant")
            base, candidate = doc["cases"]
            candidate[field] = base[field]
            if field == "material_sha256":
                for row in candidate["reviews"]:
                    row[field] = base[field]
            self.assertFalse(eligible(split(doc)))
        doc = inventory("variant")
        doc["cases"][1]["author_team"] = doc["cases"][0]["owner"]
        self.assertFalse(eligible(split(doc)))

    def test_exposure_or_missing_signoff_quarantines_the_whole_component(self):
        for key, value, reason in (
            ("public", True, "already_exposed"),
            ("debugged", True, "already_exposed"),
            ("public", None, "unknown_exposure"),
            ("debugged", None, "unknown_exposure"),
            ("reviews", None, "missing_second_review"),
        ):
            doc = inventory("left", "right")
            doc["links"] = [["left", "right"]]
            case = doc["cases"][2]
            if value is None:
                del case[key]
            else:
                case[key] = value
            group = split(doc)[1]
            self.assertEqual(group["members"], ["left", "right"])
            self.assertEqual(group["split"], "blocked")
            self.assertIn(reason, group["reasons"])

    def test_development_registry_and_custody_cannot_be_inferred(self):
        doc = inventory("slot")
        del doc["custody"]
        self.assertIn("missing_custody", split(doc)[1]["reasons"])
        doc = inventory("slot")
        del doc["cases"][0]
        self.assertIn("missing_development_inventory", split(doc)[0]["reasons"])

    def test_two_distinct_reviewers_and_separate_teams(self):
        doc = inventory("slot")
        reviews = doc["cases"][1]["reviews"]
        other = reviews.pop()
        self.assertIn("missing_second_review", split(doc)[1]["reasons"])
        reviews.append(other)
        self.assertTrue(eligible(split(doc), True))
        other["reviewer"] = "reviewer-c"
        other["team"] = reviews[0]["team"]
        self.assertFalse(eligible(split(doc)))
        other["reviewer"] = reviews[0]["reviewer"]
        with self.assertRaises(ValueError):
            normalize(doc)

    def test_role_conflicts_are_counted_without_disclosing_teams(self):
        for role in ("participant-a", "unit-executor", "author-slot", "owner-base"):
            doc = inventory("slot")
            doc["custody"]["custodian"] = role
            self.assertIn("custody_conflict", split(doc)[1]["reasons"])
        doc = inventory("slot")
        doc["cases"][1]["owner"] = "participant-b"
        doc["cases"][1]["reviews"][0]["team"] = "unit-executor"
        # This fixture reviewer also appears on the development row.
        doc["cases"][0]["reviews"][0]["team"] = "unit-executor"
        data = summary(doc, split(doc))
        self.assertEqual(
            data["blocked_groups_by_reason"], {"entrant_contributed": 1, "review_conflict": 1}
        )
        self.assertNotIn("unit-executor", json.dumps(data))

    def test_unknown_fields_unsafe_labels_missing_rights_and_stale_reviews_fail(self):
        for changes in (
            {"id": "../example"},
            {"unreviewed": "message"},
            {"debugged": 1},
            {"reviews": True},
            {"permission": {"scope": "denied", "record": "unit"}},
            {"permission": {"scope": "evaluation", "record": "unit"}, "public": True},
            {"permission": {"scope": "redistribute"}},
            {"redaction": {"status": "pending", "record": "unit"}},
            {"origin": "contributed"},
            {"material_sha256": "0" * 64},
        ):
            doc = inventory("slot")
            doc["cases"][1].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                normalize(doc)
        doc = inventory("slot")
        doc["cases"][1]["reviews"][0]["decision"] = "reject"
        with self.assertRaises(ValueError):
            normalize(doc)

    def test_reviewed_evaluation_only_material_is_counted_separately(self):
        doc = inventory("slot")
        case = doc["cases"][1]
        case["origin"] = "adapted"
        case["permission"] = {"scope": "evaluation", "record": "limited-use"}
        case["redaction"] = {"status": "reviewed", "record": "redaction-check"}
        manifest = normalize(doc)
        groups = allocate(manifest)
        self.assertTrue(eligible(groups, True))
        data = summary(manifest, groups)
        self.assertEqual(data["permissions"], {"redistribute": 1, "evaluation": 1})
        self.assertEqual(data["redactions"], {"synthetic": 1, "reviewed": 1})
        self.assertEqual(data["cases_with_two_review_teams"], 2)
        self.assertEqual(data["unknown_exposure_cases"], 0)
        self.assertNotIn("limited-use", json.dumps(data))

    def test_malformed_links_and_duplicate_cases_fail(self):
        for links in (
            [["base", "slot"], ["slot", "base"]],
            [["slot", "slot"]],
            [["base", "absent"]],
            [[]],
        ):
            doc = inventory("slot")
            doc["links"] = links
            with self.assertRaises(ValueError):
                normalize(doc)
        with self.assertRaises(ValueError):
            normalize(inventory("slot", "slot"))


class ReceiptTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.manifest = root / "inventory.json"
        self.materials = root / "materials"
        self.materials.mkdir()
        self.out = root / "public.json"
        self.opening = root / "opening.json"
        self.data = inventory("marker-a", "marker-b")
        self.data["links"] = [["marker-a", "marker-b"]]
        self.write()
        for row in self.data["cases"]:
            (self.materials / (row["id"] + ".json")).write_bytes(marker(row["id"]))

    def write(self):
        self.manifest.write_text(json.dumps(self.data), encoding="utf8")

    def commit(self):
        return commit(
            self.manifest, self.materials, out=self.out, opening=self.opening, require_candidates=True
        )

    def verify(self):
        return verify(
            self.manifest,
            self.materials,
            receipt=self.out,
            opening=self.opening,
            require_candidates=True,
        )

    def test_public_receipt_excludes_identifiers_opening_and_material(self):
        report = self.commit()
        raw = self.out.read_text(encoding="utf8")
        self.assertEqual(set(report), {"schema", "splits", "sha256"})
        self.assertEqual(report["splits"]["candidate"], {"cases": 2, "groups": 1})
        for text in (
            "marker-a",
            "test_marker",
            "participant",
            "reviewer",
            "source",
            "unit-",
            "owner",
            str(self.materials),
            fingerprint(self.materials / "base.json"),
            json.loads(self.opening.read_bytes())["nonce"],
        ):
            self.assertNotIn(text, raw)
        self.data["links"][0].reverse()
        self.data["cases"].reverse()
        self.data["custody"]["entrants"].reverse()
        for case in self.data["cases"]:
            case["reviews"].reverse()
        self.write()
        self.assertEqual(self.verify(), report)

    def test_tampering_or_a_different_opening_cannot_reuse_the_receipt(self):
        report = self.commit()
        original = deepcopy(self.data)
        self.data["custody"]["mandate"] = "other-appointment"
        self.write()
        with self.assertRaises(Conflict):
            self.verify()
        self.data = original
        self.write()
        self.out.write_text(json.dumps({**report, "identity": "extra"}), encoding="utf8")
        with self.assertRaises(Conflict):
            self.verify()
        self.out.write_text(json.dumps(report), encoding="utf8")
        self.opening.write_text(json.dumps({"nonce": "f" * 64}), encoding="utf8")
        with self.assertRaises(Conflict):
            self.verify()

    def test_changed_or_extra_material_stops_verification(self):
        self.commit()
        extra = self.materials / "extra.json"
        extra.write_bytes(marker("extra"))
        with self.assertRaises(ValueError):
            self.verify()
        extra.unlink()
        (self.materials / "base.json").write_bytes(marker("changed"))
        with self.assertRaises(ValueError):
            self.verify()

    def test_blocked_group_cannot_be_committed(self):
        self.data["links"].append(["marker-a", "base"])
        self.write()
        with self.assertRaises(Conflict):
            self.commit()
        self.assertFalse(self.out.exists())
        self.assertFalse(self.opening.exists())

    def test_distinct_destinations_and_no_overwrite(self):
        for target in (self.opening, self.materials / "public.json", self.manifest):
            with self.assertRaises(ValueError):
                commit(self.manifest, self.materials, out=target, opening=self.opening)
        self.assertFalse(self.opening.exists())
        self.commit()
        with self.assertRaises(ValueError):
            self.commit()
        self.verify()

    def test_a_new_opening_changes_the_commitment(self):
        with patch("upkeepbench.intake.receipts.secrets.token_hex", side_effect=["1" * 64, "2" * 64]):
            first = self.commit()
            self.out = self.out.with_suffix(".new")
            self.opening = self.opening.with_suffix(".new")
            second = self.commit()
        self.assertEqual(first["splits"], second["splits"])
        self.assertNotEqual(first["sha256"], second["sha256"])
        self.assertEqual(second, self.verify())
