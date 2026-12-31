"""All event records here are constructed arithmetic checks. No field evidence is generated."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from itertools import product
from pathlib import Path

from upkeepbench import __version__
from upkeepbench import validation as v
from upkeepbench.analysis.paired import MIN_ROOTS
from upkeepbench.validation.__main__ import main
from upkeepbench.validation.records import ENDPOINTS, seal
from upkeepbench.validation.scoring import exclusion

NONCE = "e" * 64


def risk(p):
    return None if p is None else dict.fromkeys(ENDPOINTS, p)


def plan(*items):
    return {
        "schema": v.PLAN,
        "kind": "constructed",
        "benchmark_version": __version__,
        "cohort_sha256": "a" * 64,
        "rules_sha256": "b" * 64,
        "permission_sha256": None,
        "independence_review_sha256": None,
        "cutoff": "2026-01-01",
        "horizon_days": 7,
        "baseline": risk(0.5),
        "predictions": [
            {"event": event, "root": root, "first": risk(first), "full": risk(full)}
            for event, root, first, full in items
        ],
    }


def outcomes(receipt, *items):
    return {
        "schema": v.OUTCOMES,
        "kind": "constructed",
        "freeze_sha256": receipt["sha256"],
        "as_of": "2026-01-08",
        "evidence_sha256": None,
        "observations": [
            {"event": event, "status": status, "recurrence": a, "rollback": b, "rework": c}
            for event, status, a, b, c in items
        ],
    }


def reseal(doc):
    return seal({k: v for k, v in doc.items() if k != "sha256"})


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.plan = plan(
            ("case-a", "family-x", 0, 1), ("case-b", "family-x", 0, 1), ("case-c", "family-y", 0, 1)
        )
        self.receipt = v.freeze(self.plan, nonce=NONCE)
        self.results = outcomes(
            self.receipt,
            ("case-a", "complete", True, False, False),
            ("case-b", "complete", False, False, True),
            ("case-c", "complete", False, False, False),
        )
        self.args = {"receipt": self.receipt, "nonce": NONCE}
        self.report = v.evaluate(self.plan, self.results, **self.args)

    def test_equal_roots_and_local_reconstruction(self):
        row = self.report["endpoints"]["any"]
        self.assertEqual((row["paired"], row["paired_positive"], row["paired_roots"]), (3, 2, 2))
        self.assertEqual(
            (row["first_brier"], row["full_brier"], row["baseline_brier"]), (0.5, 0.5, 0.25)
        )
        self.assertEqual((row["weighted_rate"], row["delta"], row["bounds"]), (0.5, 0, [0, 0]))
        self.assertEqual(row["inference"], {"reason": "constructed", "interval": None})
        self.assertTrue(self.report["review_required"])
        self.plan["predictions"].reverse()
        self.results["observations"].reverse()
        self.assertEqual(v.verify(self.plan, self.results, report=self.report, **self.args), self.report)
        text = json.dumps([self.receipt, self.report])
        for secret in ("case-a", "family-x", NONCE, "2026-01-01", "2026-01-08", "b" * 64):
            self.assertNotIn(secret, text)

    def test_partial_unknown_lost_and_unreported(self):
        p = plan(
            ("a", "x", 0, 1),
            ("b", "y", 1, 0),
            ("c", "z", None, 0.5),
            ("d", "k", 0.5, None),
            ("e", "l", None, None),
            ("f", "m", 1, 0),
        )
        receipt = v.freeze(p, nonce=NONCE)
        result = outcomes(
            receipt,
            ("a", "lost", True, None, None),
            ("b", "lost", None, None, None),
            ("c", "unknown", None, None, None),
            ("d", "complete", False, True, False),
            ("e", "partial", False, None, False),
        )
        doc = v.evaluate(p, result, receipt=receipt, nonce=NONCE)
        v.check_summary(doc, receipt=receipt)
        cov = doc["coverage"]
        self.assertEqual((cov["both"], cov["lost"], cov["unreported"]), (3, 2, 1))
        row = doc["endpoints"]["any"]
        self.assertEqual((row["known"], row["known_first"], row["known_full"]), (2, 2, 1))
        self.assertEqual((row["paired"], row["delta"], row["bounds"]), (1, 1, [-1 / 3, 1]))
        self.assertEqual(doc["endpoints"]["recurrence"]["known"], 3)
        self.assertIsNone(doc["endpoints"]["rollback"]["delta"])

    def test_missing_outcome_bounds_match_every_completion_across_unequal_roots(self):
        p = plan(("a", "x", 0, 1), ("b", "x", 0.8, 0.3), ("c", "y", 0.2, 0.9))
        receipt = v.freeze(p, nonce=NONCE)

        def score(*extra):
            labels = outcomes(receipt, ("a", "complete", True, False, False), *extra)
            doc = v.evaluate(p, labels, receipt=receipt, nonce=NONCE)
            return v.check_summary(doc, receipt=receipt)["endpoints"]["any"]

        actual = score()
        complete = [
            score(("b", "complete", b, False, False), ("c", "complete", c, False, False))["delta"]
            for b, c in product((True, False), repeat=2)
        ]
        self.assertEqual(actual["bounds"], [min(complete), max(complete)])
        self.assertEqual(actual["paired_roots"], 1)
        self.assertGreater(actual["delta"], actual["bounds"][1])

    def test_no_joint_forecasts_and_no_outcomes(self):
        for forecasts in ((None, None), (0, 1)):
            p = plan(("a", "x", *forecasts))
            receipt = v.freeze(p, nonce=NONCE)
            doc = v.evaluate(p, outcomes(receipt), receipt=receipt, nonce=NONCE)
            v.check_summary(doc, receipt=receipt)
            row = doc["endpoints"]["any"]
            self.assertIsNone(row["first_brier"])
            self.assertEqual(row["bounds"], None if forecasts[0] is None else [-1, 1])

    def test_global_event_identity_and_horizon(self):
        duplicate = plan(("a", "x", 0, 1), ("a", "y", 1, 0))
        with self.assertRaisesRegex(ValueError, "repeated event"):
            v.freeze(duplicate, nonce=NONCE)
        rows = self.results["observations"]
        for changes in (
            {"observations": rows + rows},
            {"as_of": "2026-01-07"},
            {"observations": [{**rows[0], "event": "alien"}]},
            {"observations": [{**rows[0], "status": "lost"}]},
            {"observations": [{**rows[0], "rollback": 0}]},
            {"freeze_sha256": "c" * 64},
        ):
            with self.assertRaises(ValueError):
                v.evaluate(self.plan, {**self.results, **changes}, **self.args)

    def test_nonfinite_scores_and_missing_authority_rejected(self):
        for value in (True, -0.1, 1.1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                v.freeze(plan(("a", "r", value, 1)), nonce=NONCE)
        for patch in (
            {"kind": "followup"},
            {"independence_review_sha256": "f" * 64},
            {"benchmark_version": "wrong"},
            {"baseline": {**risk(0), "any": 1}},
        ):
            with self.assertRaises(ValueError):
                v.freeze({**self.plan, **patch}, nonce=NONCE)

    def test_changes_to_the_plan_or_opening_rejected(self):
        for patch in (
            {"cohort_sha256": "f" * 64},
            {"rules_sha256": "f" * 64},
            {"baseline": risk(0.7)},
            {"horizon_days": 1},
        ):
            with self.assertRaises(ValueError):
                v.evaluate({**self.plan, **patch}, self.results, **self.args)
        for field in ("root", "first", "full"):
            changed = deepcopy(self.plan)
            changed["predictions"][0][field] = "other" if field == "root" else risk(0.4)
            with self.assertRaises(ValueError):
                v.evaluate(changed, self.results, **self.args)
        with self.assertRaises(ValueError):
            v.evaluate(self.plan, self.results, receipt=self.receipt, nonce="a" * 64)

    def test_public_arithmetic_checked_even_after_rehash(self):
        for row_patch in (
            {"delta": 0.1},
            {"baseline_brier": 0.2},
            {"paired_roots": 3},
            {"known": True},
            {"bounds": [-1, 0]},
            {"id": "case-a"},
            {"inference": {"reason": "independence_declared", "interval": [0, 0]}},
        ):
            report = deepcopy(self.report)
            report["endpoints"]["any"].update(row_patch)
            with self.assertRaises(ValueError):
                v.check_summary(reseal(report), receipt=self.receipt)
        with self.assertRaises(ValueError):
            v.check_summary({**self.report, "sha256": "0" * 64}, receipt=self.receipt)
        with self.assertRaises(ValueError):
            v.check_summary(self.report, receipt={**self.receipt, "roots": 3})
        # An aggregate reviewer cannot authenticate a replacement local evidence digest.
        different = reseal({**self.report, "outcome_sha256": "d" * 64})
        v.check_summary(different, receipt=self.receipt)
        with self.assertRaises(ValueError):
            v.verify(self.plan, self.results, report=different, **self.args)

    def test_inference_gate_on_counts_only(self):
        declaration = {"kind": "followup", "independence_declared": True, "events": 100}
        row = {"paired_roots": MIN_ROOTS - 1, "paired": 100, "paired_positive": 50}
        self.assertEqual(exclusion("any", declaration, row), "too_few_roots")
        row.update(paired_roots=MIN_ROOTS, paired=99)
        self.assertEqual(exclusion("any", declaration, row), "incomplete_coverage")
        row.update(paired=100, paired_positive=0)
        self.assertEqual(exclusion("any", declaration, row), "one_outcome_class")

    def test_cli_hand_off_without_row_data(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as log:
            p, r, key, y, report = [str(Path(tmp, x)) for x in ("p", "r", "key", "y", "report")]
            Path(p).write_text(json.dumps(self.plan), encoding="utf8")
            opts = ["--receipt", r, "--opening", key]
            main(["freeze", p, *opts])
            receipt = json.loads(Path(r).read_text(encoding="utf8"))
            Path(y).write_text(
                json.dumps({**self.results, "freeze_sha256": receipt["sha256"]}), encoding="utf8"
            )
            main(["evaluate", p, y, *opts, "--out", report])
            main(["verify", p, y, report, *opts])
            main(["check", report, "--receipt", r])
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(["evaluate", p, y, *opts, "--out", report])
            self.assertNotIn("case-a", log.getvalue() + Path(report).read_text(encoding="utf8"))
