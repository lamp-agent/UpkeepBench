"""Fixed scoring rules and public, aggregate-only receipt checks."""

from __future__ import annotations

import hashlib
import re
from fractions import Fraction

from ..intake.manifest import canonical
from .attainable import Grid

PLAN = "upkeepbench.blind.plan/1"
SUMMARY = "upkeepbench.blind.summary/1"
RECORD = "upkeepbench.blind.verdicts/1"
BRANCHES = ("changed", "normal", "peer")
BUDGET = {"calls": 5, "tokens": 8192, "elapsed_ms": 120_000}
RATES = ("first", "followup", "controls", "peer_harm", "over_budget", "complete")
COMMON = (
    "mode",
    "cohort_sha256",
    "protocol_id",
    "rules_sha256",
    "plan_sha256",
    "cases",
    "groups",
    "group_sizes",
    "budget",
)
DETAIL = (
    "execution_sha256",
    "review_sha256",
    "rates_ppm",
    "cost_milli",
    "over_budget_cases",
    "over_budget_branches",
)
PPM = 1_000_000


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


REHEARSAL_ID = digest("upkeepbench.blind.public-rehearsal/1")
RULES_SHA256 = digest(
    {
        "schema": SUMMARY,
        "branches": BRANCHES,
        "attempts_per_branch": 1,
        "branch_budget": BUDGET,
        "first_and_followup": "changed",
        "controls": "first and followup on both normal and peer",
        "peer_harm": "any branch",
        "over_budget": "any branch above any cap",
        "complete": "first and followup and controls and no peer harm and no overrun",
        "cost": "sum all branches per case, including failures",
        "aggregation": "mean within each intake component, then mean components, half even at output",
        "group_sizes": "ascending size and multiplicity only, no outcome breakdown",
    }
)


def fields(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys):
        raise ValueError("missing or unexpected fields")


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("expected a nonnegative integer within the allowed range")


def fingerprint(value):
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("expected a lowercase SHA-256 digest")


def _common(doc):
    for key in ("cohort_sha256", "protocol_id", "rules_sha256", "plan_sha256"):
        fingerprint(doc[key])
    if doc["rules_sha256"] != RULES_SHA256 or canonical(doc["budget"]) != canonical(BUDGET):
        raise ValueError("different scoring rules or budget")
    integer(doc["groups"], 1)
    integer(doc["cases"], doc["groups"])
    if doc["cohort_sha256"] == doc["plan_sha256"]:
        raise ValueError("cohort and plan commitments must differ")
    if type(doc["group_sizes"]) is not list:
        raise ValueError("expected a group-size histogram")
    size = n = g = 0
    for pair in doc["group_sizes"]:
        if type(pair) is not list or len(pair) != 2:
            raise ValueError("expected a group size and multiplicity")
        integer(pair[0], size + 1)
        integer(pair[1], 1)
        size, count = pair
        n, g = n + size * count, g + count
    if (n, g) != (doc["cases"], doc["groups"]):
        raise ValueError("inconsistent group-size histogram")
    if doc["mode"] == "rehearsal":
        if doc["protocol_id"] != REHEARSAL_ID or (doc["cases"], doc["groups"]) != (2, 1):
            raise ValueError("different public rehearsal")
    elif doc["mode"] != "candidate" or doc["protocol_id"] == REHEARSAL_ID:
        raise ValueError("unknown mode or rehearsal protocol presented as candidate")


def check_plan(plan):
    fields(plan, ("schema", *COMMON))
    if plan["schema"] != PLAN:
        raise ValueError("unknown public plan")
    _common(plan)
    return plan


def check_summary(doc):
    """Check public arithmetic and format only. The private records remain with the holder."""
    fields(doc, ("schema", *COMMON, *DETAIL, "summary_sha256"))
    if doc["schema"] != SUMMARY:
        raise ValueError("unknown summary")
    _common(doc)
    for key in ("execution_sha256", "review_sha256", "summary_sha256"):
        fingerprint(doc[key])
    if len({doc[k] for k in ("execution_sha256", "review_sha256", "plan_sha256", "cohort_sha256")}) != 4:
        raise ValueError("different records cannot share a commitment")
    if doc["summary_sha256"] != digest({k: v for k, v in doc.items() if k != "summary_sha256"}):
        raise ValueError("changed public summary")
    rates, costs = doc["rates_ppm"], doc["cost_milli"]
    fields(rates, RATES)
    fields(costs, BUDGET)
    for value in (*rates.values(), *costs.values()):
        integer(value)
    if max(rates.values()) > PPM:
        raise ValueError("invalid rate")
    necessary = [rates[k] for k in ("first", "followup", "controls")]
    necessary += [PPM - rates[k] for k in ("peer_harm", "over_budget")]
    # Marginal rates bound the intersection, allowing for rounding of six fields.
    if not sum(necessary) - 4 * PPM - 3 <= rates["complete"] <= min(necessary):
        raise ValueError("impossible complete rate")
    bad, branches = doc["over_budget_cases"], doc["over_budget_branches"]
    integer(bad)
    integer(branches)
    if bad > doc["cases"] or not bad <= branches <= bad * len(BRANCHES):
        raise ValueError("impossible overrun counts")
    if bad == 0 and (
        rates["over_budget"] or any(costs[k] > len(BRANCHES) * cap * 1000 for k, cap in BUDGET.items())
    ):
        raise ValueError("unaccounted overrun")
    grid = Grid(doc["group_sizes"])
    for name, rate in rates.items():
        grid.check(rate, PPM, count=bad if name == "over_budget" else None)
    for name, amount in costs.items():
        grid.check(amount, 1000, cap=None if bad else len(BRANCHES) * BUDGET[name])
    # Each overrun uses at least cap + 1 units on one meter. Allow half a
    # milli-unit of upward rounding uncertainty on the reported cost means.
    possible = sum(Fraction(2 * costs[k] + 1, 2000 * (cap + 1)) for k, cap in BUDGET.items())
    denominator = doc["groups"] * doc["group_sizes"][-1][0]
    if possible < max(Fraction(branches, denominator), Fraction(2 * rates["over_budget"] - 1, 2 * PPM)):
        raise ValueError("insufficient costs for reported overruns")
    return doc


def check_pair(plan, summary):
    check_plan(plan)
    check_summary(summary)
    if any(plan[k] != summary[k] for k in COMMON):
        raise ValueError("summary belongs to another public plan")
    return summary


def _score(rows):
    changed = rows["changed"]
    facts = {
        "first": changed["first"],
        "followup": changed["followup"],
        "controls": all(rows[b]["first"] and rows[b]["followup"] for b in ("normal", "peer")),
        "peer_harm": any(row["peer_harm"] for row in rows.values()),
    }
    over = sum(any(row["cost"][k] > cap for k, cap in BUDGET.items()) for row in rows.values())
    facts["over_budget"] = over > 0
    facts["complete"] = (
        facts["first"]
        and facts["followup"]
        and facts["controls"]
        and not facts["peer_harm"]
        and not over
    )
    for k in BUDGET:
        facts[k] = sum(row["cost"][k] for row in rows.values())
    return facts, over


def aggregate(groups, rows):
    scores = {}
    over_cases = over_branches = 0
    for key, verdicts in rows.items():
        scores[key], over = _score(verdicts)
        over_cases += int(over > 0)
        over_branches += over

    def mean(key, scale):
        total = sum(Fraction(sum(scores[i][key] for i in group), len(group)) for group in groups)
        return round(total * scale / len(groups))

    return {
        "rates_ppm": {k: mean(k, PPM) for k in RATES},
        "cost_milli": {k: mean(k, 1000) for k in BUDGET},
        "over_budget_cases": over_cases,
        "over_budget_branches": over_branches,
    }
