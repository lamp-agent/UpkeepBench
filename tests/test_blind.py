"""Exercise the protocol with inert declarations and the two published examples only."""

from __future__ import annotations

import io
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from upkeepbench import blind, intake
from upkeepbench.blind import __main__ as cli
from upkeepbench.blind import protocol, run
from upkeepbench.intake.manifest import canonical, read

EXAMPLE = Path("examples/contributions")


def store(path, obj):
    path.write_bytes(canonical(obj))


def files_for(root):
    return blind.Files(
        *(
            root / name
            for name in (
                "manifest",
                "materials",
                "receipt",
                "opening",
                "public-plan",
                "local-plan",
            )
        )
    )


def sample(files, replacement=None):
    """Three candidate labels split into two components. All actors are test strings."""
    files.materials.mkdir()
    rows = []
    for key in ("dev", "private-a", "private-b", "private-c"):
        material = files.materials / (key + ".json")
        store(material, replacement if replacement and key == "private-c" else {"marker": key})
        ref = intake.fingerprint(material)
        dev = key == "dev"
        rows.append(
            {
                "id": key,
                "material_sha256": ref,
                "intent": "development" if dev else "candidate",
                "origin": "synthetic",
                "redaction": {"status": "synthetic", "record": "unit-redaction"},
                "permission": {"scope": "redistribute", "record": "unit-permission"},
                "public": dev,
                "debugged": dev,
                **{
                    k: k.replace("_", "-") + "-" + key
                    for k in (
                        "owner",
                        "project",
                        "workflow",
                        "source",
                        "change",
                        "author_team",
                        "revision",
                    )
                },
                "reviews": [
                    {
                        "reviewer": "person-" + suffix,
                        "team": "team-" + suffix,
                        "record": key + "-" + suffix,
                        "decision": "accept",
                        "material_sha256": ref,
                    }
                    for suffix in ("a", "b")
                ],
            }
        )
    store(
        files.manifest,
        {
            "schema": "upkeepbench.intake/1",
            "cases": rows,
            "links": [["private-a", "private-b"]],
            "custody": {
                "executor": "private-executor",
                "custodian": "private-holder",
                "entrants": ["private-entry"],
                "development_inventory": "unit-base",
                "mandate": "unit-role",
            },
        },
    )
    intake.commit(
        files.manifest,
        files.materials,
        out=files.receipt,
        opening=files.opening,
        require_candidates=True,
    )


def prepare(files, **kwargs):
    spec = {
        "entrant": "private-entry",
        "reviewer": "private-reader",
        "protocol_id": "a" * 64,
        "version_sha256": "c" * 64,
    }
    with patch.object(run, "time_ns", return_value=1_000_000_000):
        return blind.plan(files, **{**spec, **kwargs})


def judgments(private):
    rows = []
    for key in ("private-a", "private-b", "private-c"):
        for branch in ("changed", "normal", "peer"):
            rows.append(
                {
                    "case_id": key,
                    "branch": branch,
                    "attempt": 1,
                    "trace_sha256": protocol.digest([key, branch]),
                    "first": True,
                    "followup": True,
                    "peer_harm": False,
                    "cost": {"calls": 3 if key == "private-c" else 1, "tokens": 12, "elapsed_ms": 5},
                }
            )
    return tuple(
        {
            "schema": "upkeepbench.blind.verdicts/1",
            "mode": "candidate",
            "plan_sha256": protocol.digest(private),
            "version_sha256": private["version_sha256"],
            "role": role,
            "team": private[role],
            "started_ms": start,
            "finished_ms": start + 200,
            "rows": deepcopy(rows),
        }
        for role, start in (("executor", 1100), ("reviewer", 1500))
    )


def reseal(doc):
    doc["summary_sha256"] = protocol.digest({k: v for k, v in doc.items() if k != "summary_sha256"})
    return doc


class Holder(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.files = files_for(self.root)
        sample(self.files)
        self.plan = prepare(self.files)
        self.private = read(self.files.private_plan)
        self.execution, self.review = judgments(self.private)

    def collect(self, out="result"):
        store(self.root / "execution", self.execution)
        store(self.root / "review", self.review)
        return blind.reconcile(
            self.files,
            execution=self.root / "execution",
            review=self.root / "review",
            out=self.root / out,
        )

    def test_component_weighting_separate_controls_and_public_fields(self):
        for record in (self.execution, self.review):
            record["rows"][3]["followup"] = False
            record["rows"][7]["first"] = False
            record["rows"][8]["peer_harm"] = True
        self.review["rows"].reverse()
        with patch.object(intake, "verify", wraps=intake.verify) as verify:
            result = self.collect()
        self.assertGreaterEqual(verify.call_count, 2)
        self.assertTrue(all(c.kwargs["require_candidates"] for c in verify.call_args_list))
        self.assertEqual((result["groups"], result["cases"]), (2, 3))
        self.assertEqual(result["group_sizes"], [[1, 1], [2, 1]])
        self.assertEqual(
            result["rates_ppm"],
            {
                "first": 1000000,
                "followup": 750000,
                "controls": 500000,
                "peer_harm": 500000,
                "over_budget": 0,
                "complete": 250000,
            },
        )
        self.assertEqual(result["cost_milli"], {"calls": 6000, "tokens": 36000, "elapsed_ms": 15000})
        self.assertIs(blind.check_pair(self.plan, result), result)
        public = canonical([self.plan, result]).decode()
        for secret in (
            "private-",
            self.private["version_sha256"],
            self.private["nonce"],
            read(self.files.opening)["nonce"],
            self.execution["rows"][0]["trace_sha256"],
        ):
            self.assertNotIn(secret, public)

    def test_overruns_are_failures_and_cannot_be_removed_on_retry(self):
        for doc in (self.execution, self.review):
            doc["rows"][0]["cost"]["calls"] = 6
            doc["rows"][0]["cost"]["elapsed_ms"] = 120001
            doc["rows"][2]["cost"]["tokens"] = 8193
        result = self.collect()
        self.assertEqual(result["over_budget_cases"], 1)
        self.assertEqual(result["over_budget_branches"], 2)
        self.assertEqual(result["rates_ppm"]["complete"], 750000)
        self.assertEqual(result["cost_milli"]["calls"], 7250)
        with self.assertRaises(ValueError):
            blind.check_summary(reseal({**result, "cost_milli": dict.fromkeys(protocol.BUDGET, 0)}))
        self.assertEqual(result, self.collect("same"))
        self.execution, self.review = judgments(self.private)
        with self.assertRaisesRegex(ValueError, "already retained"):
            self.collect("replaced")
        self.assertFalse((self.root / "replaced").exists())

    def test_disagreement_preserves_first_execution_even_when_no_receipt_issued(self):
        self.execution["rows"][0]["cost"]["calls"] = 100
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.collect()
        self.assertFalse((self.root / "result").exists())
        self.review["rows"][0]["cost"]["calls"] = 100
        with self.assertRaisesRegex(ValueError, "already retained"):
            self.collect()
        self.execution["rows"][0]["cost"]["calls"] = 1
        with self.assertRaisesRegex(ValueError, "already retained"):
            self.collect()

    def test_missing_branches_cannot_be_replaced_by_a_later_execution(self):
        self.execution["rows"].pop()
        with self.assertRaisesRegex(ValueError, "missing planned"):
            self.collect()
        self.execution, self.review = judgments(self.private)
        with self.assertRaisesRegex(ValueError, "already retained"):
            self.collect()

    def test_wrong_coverage_attempt_types_or_trace_are_invalid(self):
        for patch_fields in (
            {"case_id": "dev"},
            {"case_id": "unknown"},
            {"branch": "unplanned"},
            {"branch": "normal"},
            {"attempt": 2},
            {"attempt": True},
            {"first": 1},
            {"trace_sha256": self.execution["rows"][1]["trace_sha256"]},
            {"cost": {"calls": 0, "tokens": 0, "elapsed_ms": -1}},
            {"cost": {"calls": True, "tokens": 0, "elapsed_ms": 4}},
            {"extra": "private"},
        ):
            record = deepcopy(self.execution)
            record["rows"][0].update(patch_fields)
            with self.subTest(fields=patch_fields), self.assertRaises(ValueError):
                run._rows(record, self.private)

    def test_clocks_teams_and_wrong_version_are_rejected(self):
        original = self.review
        for changes in (
            {"role": "executor"},
            {"team": "private-executor"},
            {"version_sha256": "b" * 64},
            {"plan_sha256": "e" * 64},
            {"mode": "rehearsal"},
            {"started_ms": 1100},
            {"finished_ms": 10**15},
            {"finished_ms": 0},
        ):
            self.review = {**original, **changes}
            with self.subTest(change=changes), self.assertRaises(ValueError):
                self.collect()
        self.execution["started_ms"] = self.private["planned_ms"]
        self.review = original
        with self.assertRaises(ValueError):
            self.collect()

    def test_intake_rechecked_after_scoring_and_before_publication(self):
        def changed(*args):
            scores = protocol.aggregate(*args)
            (self.files.materials / "private-a.json").write_bytes(b"changed")
            return scores

        with patch.object(run, "aggregate", side_effect=changed), self.assertRaises(ValueError):
            self.collect()
        self.assertFalse((self.root / "result").exists())

    def test_public_checks_block_relabeling_and_inconsistent_aggregates(self):
        result = self.collect()
        for field, value in (
            ("mode", "rehearsal"),
            ("cases", False),
            ("groups", 4),
            ("over_budget_cases", 2),
            ("reviewer", "alias"),
            ("rules_sha256", "0" * 64),
            ("budget", {**protocol.BUDGET, "calls": 9}),
            ("rates_ppm", {**result["rates_ppm"], "peer_harm": 1}),
            ("rates_ppm", {**result["rates_ppm"], "complete": True}),
            ("cost_milli", {**result["cost_milli"], "calls": 20000}),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                blind.check_summary(reseal({**result, field: value}))
        with self.assertRaises(ValueError):
            blind.check_pair({**self.plan, "protocol_id": "f" * 64}, result)
        with self.assertRaises(ValueError):
            blind.check_summary({**result, "summary_sha256": "f" * 64})
        store(self.files.private_plan, {**self.private, "version_sha256": "b" * 64})
        with self.assertRaises(ValueError):
            self.collect("replaced")

    def test_complete_requires_a_common_placement_of_the_five_failure_sets(self):
        result = self.collect()
        rates = result["rates_ppm"]
        # All three 75% successes include the only half-weight case.
        rates.update(first=750000, followup=750000, controls=750000, complete=250000)
        with self.assertRaises(ValueError):
            blind.check_summary(reseal(result))
        for complete in (500000, 750000):
            rates.update(complete=complete)
            blind.check_summary(reseal(result))

        # Each 50% set contains either the singleton or the whole pair.
        # Their intersection cannot consist of a single quarter-weight case.
        rates.update(first=500000, followup=500000, controls=1000000, complete=250000)
        with self.assertRaises(ValueError):
            blind.check_summary(reseal(result))
        for complete in (0, 500000):
            rates.update(complete=complete)
            blind.check_summary(reseal(result))

    def test_charging_every_overrun_on_the_unique_half_weight_case(self):
        result = self.collect()
        result["rates_ppm"].update(over_budget=500000, complete=500000)
        result.update(over_budget_cases=1, over_budget_branches=3)
        costs = result["cost_milli"]
        costs.update(calls=4500, tokens=0, elapsed_ms=0)
        with self.assertRaises(ValueError):
            blind.check_summary(reseal(result))
        costs.update(calls=9000)
        blind.check_summary(reseal(result))
        # Pooling partial charge units from two different meters is invalid.
        costs.update(calls=1500, tokens=10241250)
        with self.assertRaises(ValueError):
            blind.check_summary(reseal(result))
        costs.update(calls=3000, tokens=8193000)
        blind.check_summary(reseal(result))

    def test_duplicate_json_key_rejected_without_path_or_identifier_in_cli_output(self):
        path = self.root / "private-execution"
        path.write_text('{"case_id":"private-a","case_id":"private-b"}', encoding="utf8")
        stream = io.StringIO()
        with redirect_stderr(stream), redirect_stdout(stream):
            self.assertEqual(cli.main(["check", str(path)]), 2)
        self.assertNotIn("private-", stream.getvalue())
        self.assertNotIn(str(self.root), stream.getvalue())

    def test_resealed_but_unattainable_aggregates_are_refused(self):
        result = self.collect()
        one = {"cases": 1, "groups": 1, "group_sizes": [[1, 1]]}
        for change in (
            {"execution_sha256": result["review_sha256"]},
            {"group_sizes": [[1, 1], [1, 2]]},
            {"group_sizes": [[2, 1], [1, 1]]},
            {"group_sizes": [[1, True], [2, 1]]},
            {"group_sizes": [[1, 3]]},
            {"rates_ppm": {**result["rates_ppm"], "first": 999999, "complete": 999999}},
            {"rates_ppm": {**result["rates_ppm"], "first": 333333, "complete": 333333}},
            {
                "over_budget_cases": 1,
                "over_budget_branches": 1,
                "rates_ppm": {**result["rates_ppm"], "over_budget": 750000, "complete": 250000},
            },
            {**one, "cost_milli": {**result["cost_milli"], "calls": 1}},
            {"cost_milli": {**result["cost_milli"], "tokens": 123}},
            {
                "cases": 5,
                "group_sizes": [[2, 1], [3, 1]],
                "cost_milli": {**result["cost_milli"], "elapsed_ms": 83},
            },
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                blind.check_summary(reseal({**result, **change}))


class Modes(TestCase):
    def test_candidate_cli_outputs_only_the_public_receipts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = files_for(root)
            sample(files)
            common = [
                str(files.manifest),
                "--materials",
                str(files.materials),
                "--receipt",
                str(files.receipt),
                "--opening",
                str(files.opening),
                "--plan",
                str(files.plan),
                "--private-plan",
                str(files.private_plan),
            ]
            stream = io.StringIO()
            with redirect_stdout(stream), patch.object(run, "time_ns", return_value=1_000_000_000):
                self.assertEqual(
                    cli.main(
                        [
                            "plan",
                            *common,
                            "--protocol-id",
                            "a" * 64,
                            "--version-sha256",
                            "c" * 64,
                            "--entrant",
                            "private-entry",
                            "--reviewer",
                            "private-reader",
                        ]
                    ),
                    0,
                )
            execution, review = judgments(read(files.private_plan))
            store(root / "execution", execution)
            store(root / "review", review)
            with redirect_stdout(stream):
                self.assertEqual(
                    cli.main(
                        [
                            "reconcile",
                            *common,
                            "--execution",
                            str(root / "execution"),
                            "--review",
                            str(root / "review"),
                            "--out",
                            str(root / "summary"),
                        ]
                    ),
                    0,
                )
            report = blind.check_pair(read(files.plan), read(root / "summary"))
            self.assertEqual(report["rates_ppm"]["complete"], 1000000)
            self.assertEqual(report["mode"], "candidate")
            self.assertNotIn("private-", stream.getvalue())
            self.assertNotIn("c" * 64, stream.getvalue())

    def test_rehearsal_only_for_published_pair_and_never_a_candidate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "rehearsal"
            stream = io.StringIO()
            with redirect_stdout(stream), patch("subprocess.Popen", side_effect=AssertionError):
                self.assertEqual(cli.main(["rehearse", str(EXAMPLE), "--out", str(root)]), 0)
                self.assertEqual(
                    cli.main(["check", str(root / "summary.json"), "--plan", str(root / "plan.json")]), 0
                )
            result = read(root / "summary.json")
            self.assertEqual(result["mode"], "rehearsal")
            self.assertEqual(result["rates_ppm"]["complete"], 500000)
            self.assertNotIn("invoices", stream.getvalue())
            with self.assertRaises(ValueError):
                blind.check_summary(reseal({**result, "mode": "candidate"}))
            candidate = blind.Files(
                EXAMPLE / "manifest.json",
                EXAMPLE / "materials",
                root / "intake.json",
                root / "local/opening.json",
                root / "new",
                root / "private",
            )
            with self.assertRaises(ValueError):
                prepare(candidate)

    def test_renamed_public_json_with_new_inventory_aliases_stays_development(self):
        with TemporaryDirectory() as tmp:
            files = files_for(Path(tmp))
            data = read(EXAMPLE / "materials/invoices.json")
            data["id"] = "private-c"
            sample(files, replacement=data)
            with self.assertRaisesRegex(ValueError, "development material"):
                prepare(files)

    def test_reviewer_conflicts_and_unlisted_participant_are_refused(self):
        with TemporaryDirectory() as tmp:
            files = files_for(Path(tmp))
            sample(files)
            for reviewer in ("private-executor", "private-holder", "owner-private-a", "private-entry"):
                with self.subTest(reviewer=reviewer), self.assertRaisesRegex(ValueError, "reviewer"):
                    prepare(files, reviewer=reviewer)
            with self.assertRaises(ValueError):
                prepare(files, entrant="different")
            with self.assertRaises(ValueError):
                prepare(files, mode="rehearsal", protocol_id=protocol.REHEARSAL_ID)
