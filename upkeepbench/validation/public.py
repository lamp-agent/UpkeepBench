"""Audit the internal consistency of an aggregate handoff without opening private records."""

from __future__ import annotations

from fractions import Fraction
from itertools import product
from math import lcm, sqrt, ulp
from typing import NamedTuple

from ..intake.manifest import canonical
from .records import (
    COVERAGE,
    ENDPOINTS,
    PUBLIC,
    RECEIPT,
    REPORT,
    STATUS,
    TARGETS,
    check_hash,
    digest,
    fields,
    metadata,
    number,
    require,
)
from .scoring import COUNTS, SCORES, evaluate, exclusion


def _count(value, low=0, high=None):
    require(type(value) is int and low <= value and (high is None or value <= high), "invalid count")


def _subset(roots, size, all_roots, total):
    # Every missing root would require at least one omitted event.
    _count(roots, max(int(size > 0), all_roots - (total - size)), min(size, all_roots))


def _sealed(data):
    check_hash(data["sha256"])
    expected = digest({k: v for k, v in data.items() if k != "sha256"})
    require(data["sha256"] == expected, "public digest mismatch")


def _scores(row, baseline):
    # The producer rounds each rational estimate once, independently. Compare
    # the exact binary64 values allowing at most half a step per input.
    def error(x):
        return Fraction(ulp(x)) / 2

    a, b, d = (row[key] for key in ("first_brier", "full_brier", "delta"))
    diff = abs(Fraction(a) - Fraction(b) - Fraction(d))
    require(diff <= error(a) + error(b) + error(d), "inconsistent Brier difference")
    p = Fraction(str(baseline))
    mean, loss = row["weighted_rate"], row["baseline_brier"]
    diff = abs(p**2 + Fraction(mean) * (1 - 2 * p) - Fraction(loss))
    require(diff <= error(loss) + error(mean) * abs(1 - 2 * p), "inconsistent baseline loss")


def _upper_rate(n, p, roots):
    # A positive event contributes at most 1/roots. A negative event contributes
    # at least 1/(roots * largest possible root size) to the complementary rate.
    return min(Fraction(p, roots), 1 - Fraction(n - p, roots * (n - roots + 1)))


def _rate(n, p, roots, value):
    low, high = 1 - _upper_rate(n, n - p, roots), _upper_rate(n, p, roots)
    require(float(low) <= value <= float(high), "impossible equal-root outcome rate")
    if low == high:
        return
    if p == 1 or n - p == 1:
        # The sole minority event is in a root of some integer size s.
        # Its weight must round to 1/(roots*s), or to its complement.
        share = Fraction(value) if p == 1 else 1 - Fraction(value)
        if share:
            largest = n - roots + 1
            nearest = min(largest, max(1, int(1 / (roots * share))))
            for size in (nearest, min(nearest + 1, largest)):
                weight = Fraction(1, roots * size)
                if float(weight if p == 1 else 1 - weight) == value:
                    return
            raise ValueError("impossible singleton outcome weight")
        return
    # Root means are rational. Keep the exact lattice test only while the
    # spacing can be distinguished after the public conversion to binary64.
    common = 1
    unit = Fraction(ulp(value))
    for size in range(1, n - roots + 2):
        common = lcm(common, size)
        divisor = roots * common
        if unit * divisor >= 1:
            return
    nearest = Fraction(round(Fraction(value) * divisor), divisor)
    require(float(nearest) == value, "outcome rate off the attainable grid")


def _bounds(row, cov):
    n, r = row["paired"], row["paired_roots"]
    total, groups = cov["both"], cov["both_roots"]
    bounds = row["bounds"]
    if not total:
        require(bounds is None, "bounds without common predictions")
        return
    _range(bounds)
    if n == total:
        require(bounds[0] == row["delta"] == bounds[1], "bounds differ without missing labels")
        return
    # Missing rows can reduce each observed root's weight. Count wholly
    # missing roots before allowing for that shift among the observed roots.
    unknown = float(_upper_rate(total, total - n, groups))
    dilution = unknown - (groups - r) / groups
    center = (row["delta"] or 0) * (r / groups)
    if groups == 1:
        center *= n / total
        dilution = 0
    low, high = bounds
    if not n:
        require(low <= 0 <= high, "unresolved differences must span zero")
    half_width = (high - low) / 2
    tol = 8 * ulp(1.0)
    require(half_width <= unknown + tol, "impossible missing-label width")
    # An unresolved row with probabilities a,b contributes half-width t=|a-b|
    # and a midpoint of magnitude at most t*(1-t). Apply concavity across rows.
    shift = half_width * max(0, 1 - half_width / unknown) if unknown else 0
    require(abs((high + low) / 2 - center) <= dilution + shift + tol, "impossible missing-label bounds")


def _interval(row):
    values = row["inference"]["interval"]
    _range(values)
    groups, delta = row["paired_roots"], row["delta"]
    for edge in values:
        # The other g-1 roots each contribute between -1 and 1. Every
        # bootstrap draw must also stay in the feasible range of one root.
        upper = float(Fraction(1 + edge) / groups)
        lower = float(Fraction(1 - edge) / groups)
        tol = 8 * ulp(1.0)
        require(upper <= 1 + delta + tol and lower <= 1 - delta + tol, "impossible bootstrap interval")
        share = float(Fraction(edge) / groups)
        require(
            -row["full_brier"] - tol <= share <= row["first_brier"] + tol,
            "interval outside loss support",
        )


def _range(value):
    require(type(value) is list and len(value) == 2, "expected a two-sided range")
    for x in value:
        number(x, -1, 1)
    require(value[0] <= value[1], "reversed range")


def _coverage(report, receipt):
    fields(
        receipt,
        (
            "schema",
            *PUBLIC,
            "predictions_sha256",
            "coverage",
            "sha256",
            "permission_commitment",
            "review_commitment",
        ),
    )
    fields(
        report,
        (
            "schema",
            *PUBLIC,
            "coverage",
            "endpoints",
            "review_required",
            "freeze_sha256",
            "outcome_sha256",
            "evidence_commitment",
            "sha256",
        ),
    )
    require(receipt["schema"] == RECEIPT and report["schema"] == REPORT, "different public schema")
    require(report["review_required"] is True, "missing review requirement")
    metadata(receipt)
    for key in PUBLIC:
        require(canonical(receipt[key]) == canonical(report[key]), "summary does not match forecast")
    _count(report["events"], 1)
    _count(report["roots"], 1, report["events"])
    require(type(receipt["independence_declared"]) is bool, "invalid review status")
    if receipt["kind"] == "constructed":
        require(not receipt["independence_declared"], "constructed review claim")
    followup = receipt["kind"] == "followup"
    for present, value in (
        (followup, receipt["permission_commitment"]),
        (followup, report["evidence_commitment"]),
        (receipt["independence_declared"], receipt["review_commitment"]),
    ):
        if present:
            check_hash(value)
        else:
            require(value is None, "unexpected evidence commitment")
    check_hash(receipt["predictions_sha256"])
    check_hash(report["outcome_sha256"])
    _sealed(receipt)
    require(receipt["sha256"] == report["freeze_sha256"], "wrong public forecast receipt")
    cov = report["coverage"]
    fields(receipt["coverage"], (*COVERAGE, "both_roots"))
    fields(cov, (*COVERAGE, "both_roots", *STATUS))
    for value in cov.values():
        _count(value)
    for name, count in receipt["coverage"].items():
        _count(count)
        require(cov[name] == count, "prediction coverage changed")
    for keys in (COVERAGE, STATUS):
        require(sum(cov[k] for k in keys) == report["events"], "coverage counts disagree")
    _subset(cov["both_roots"], cov["both"], report["roots"], report["events"])


def _endpoint(target, row, doc):
    fields(row, (*COUNTS, *SCORES, "bounds", "inference"))
    for key in COUNTS:
        _count(row[key])
    c = doc["coverage"]
    n, p = row["paired"], row["paired_positive"]
    total, positive = row["known"], row["positive"]
    _count(total, c["complete"], c["complete"] + c["partial"] + c["lost"])
    _count(total - positive, 0, c["complete"] + c["partial"])
    _count(n, 0, c["both"])
    _count(p, 0, min(n, positive))
    _count(n - p, 0, total - positive)
    _subset(row["paired_roots"], n, c["both_roots"], c["both"])
    unmatched = total - n
    for arm in ("first", "full"):
        extra = row["known_" + arm] - n
        _count(extra, 0, c[arm + "_only"])
        unmatched -= extra
    _count(unmatched, 0, c["neither"])

    if n:
        for key in SCORES:
            number(row[key], -1 if key == "delta" else 0)
        _rate(n, p, row["paired_roots"], row["weighted_rate"])
        _scores(row, doc["baseline"][target])
    else:
        require(all(row[k] is None for k in SCORES), "score without a matched event")

    _bounds(row, c)

    info = row["inference"]
    fields(info, ("reason", "interval"))
    reason = exclusion(target, doc, row)
    if reason is None and info["reason"] == "independence_declared":
        _interval(row)
    else:
        require(
            info["reason"] == (reason or "constant_root_deltas") and info["interval"] is None,
            "unsupported inference",
        )


def _single_options(row):
    """Possible (first, full) risks of one event, including an unresolved label."""
    if row["paired"]:
        errors = (sqrt(row["first_brier"]), sqrt(row["full_brier"]))
        return (tuple(1 - e for e in errors) if row["paired_positive"] else errors,)

    # With risks a,b, the two possible Brier differences have half-width
    # |a-b| and midpoint (a-b)*(a+b-1). Their order is unobserved.
    low, high = row["bounds"]
    width = high - low
    if width <= ulp(1.0):
        return (None,)  # The two arms agree to rounding precision.
    total = 1 + (high + low) / width
    first, full = (total + width / 2) / 2, (total - width / 2) / 2
    return ((first, full), (1 - first, 1 - full))


def _single_consistent(primary, *parts):
    tol = 32 * ulp(1.0)
    fixed = [pair for pair in parts if pair is not None]
    if primary is None:
        # Smallest common risk that dominates every fixed component.
        peak = max((max(pair) for pair in fixed), default=0)
        primary = (peak, peak)
    # A free component must use the same risk for both arms. Its largest
    # feasible value maximizes the available sum simultaneously on both.
    extra = (len(parts) - len(fixed)) * min(primary)
    for arm, risk in enumerate(primary):
        values = [pair[arm] for pair in fixed]
        if not -tol <= risk <= 1 + tol or min(values, default=0) < -tol:
            return False
        if not max(values, default=0) - tol <= risk <= sum(values) + extra + tol:
            return False
    return True


class _Moments(NamedTuple):
    min_loss: float
    max_loss: float
    min_risk: float
    max_risk: float


def _moments(row, arm, total, groups):
    """Bound losses and risks on a common population despite different missing labels."""
    n, roots = row["paired"], row["paired_roots"]
    if not n:
        return _Moments(0, 0, 0, 1)
    # When missing labels rejoin a root, every observed row's relative
    # weight changes by (roots/groups) * (observed size / original size).
    extra = total - n - (groups - roots)
    large = roots / groups
    small = large * float(Fraction(1, 1 + extra))
    if groups == 1:
        small = large = n / total
    lost = float(_upper_rate(total, total - n, groups))

    loss, rate = row[arm], row["weighted_rate"]
    # On positives, probability = 1 - absolute error. On negatives it is
    # absolute error. Bound each mean error using e² <= e and Cauchy-Schwarz.
    lower = rate + max(0, loss - rate) - sqrt(rate * min(rate, loss))
    upper = rate - max(0, loss - (1 - rate)) + sqrt((1 - rate) * min(1 - rate, loss))
    return _Moments(small * loss, large * loss, small * lower, min(1, large * upper + lost))


def _losses(primary, parts, total, groups, *, include_bounds=True):
    tol = 32 * ulp(1.0)
    width_limits = [[0, 0] for _ in range(1 + len(parts))]
    negatives = primary["paired"] - primary["paired_positive"]
    negative_mass = (
        1 - primary["weighted_rate"]
        if primary["paired"] == total
        else float(_upper_rate(total, negatives, groups))
    )
    for arm in ("first_brier", "full_brier"):
        main = _moments(primary, arm, total, groups)
        sub = [_moments(row, arm, total, groups) for row in parts]
        # A known positive composite has at least one positive witness.
        # For a negative composite, its risk cannot exceed the sum of the
        # component risks. Treat unobserved losses as zero on both sides.
        require(
            sqrt(main.min_loss) <= sum(sqrt(s.max_loss) for s in sub) + tol
            and main.min_loss <= sum(s.max_loss for s in sub) + negative_mass + tol,
            "incoherent composite loss",
        )
        for row, part in zip(parts, sub):
            # If the composite is positive and this component is negative,
            # their absolute errors sum to at most one. Else each is <= 1.
            positives = row["paired_positive"]
            same = float(_upper_rate(total, negatives + positives, groups))
            if row["paired"] == primary["paired"] == total:
                same = negative_mass + row["weighted_rate"]
            require(main.min_loss + part.min_loss <= 1 + same + tol, "incoherent composite loss")

        low = max(main.min_risk, *(s.min_risk for s in sub))
        high = min(main.max_risk, sum(s.max_risk for s in sub))
        require(low <= high + tol, "incoherent composite loss and risk")
        spans = [(low, high)] + [(s.min_risk, min(s.max_risk, high)) for s in sub]
        for limits, (a, b) in zip(width_limits, spans):
            limits[0] += b
            limits[1] += 1 - a

    if not include_bounds:
        return
    # For an unknown outcome, |first-full| cannot exceed either the sum
    # of the two probabilities or the sum of their complements.
    for row, limits in zip([primary, *parts], width_limits):
        low, high = row["bounds"]
        require((high - low) / 2 <= min(limits) + tol, "incompatible missing-label risks")


def _composite(rows, coverage):
    primary = rows["any"]
    parts = [rows[t] for t in TARGETS]
    total = sum(coverage[k] for k in COVERAGE)
    both = coverage["both"]

    # A fully observed triple is known as a composite in the very same
    # prediction bucket. Moving it between the arms can hide selection.
    def known(row):
        first = row["known_first"] - row["paired"]
        full = row["known_full"] - row["paired"]
        return (row["known"] - row["paired"] - first - full, first, full, row["paired"])

    minimum, maximum, unpaired_max = 0, 0, 0
    for index, key in enumerate(COVERAGE):
        sizes = [known(part)[index] for part in parts]
        common = max(0, sum(sizes) - 2 * coverage[key])
        _count(known(primary)[index], common, sum(sizes))
        minimum += common
        limit = min(*sizes, known(primary)[index])
        maximum += limit
        if key != "both":
            unpaired_max += limit
    _count(coverage["complete"], minimum, maximum)
    # Check the paired and unpaired partitions separately. A positive on
    # one side cannot explain a composite positive on the other side.
    def counts(row, paired):
        n, p = row["paired"], row["paired_positive"]
        if not paired:
            n, p = row["known"] - n, row["positive"] - p
        return p, n - p

    for paired, size in ((True, both), (False, total - both)):
        positive, negative = counts(primary, paired)
        positives, negatives = zip(*(counts(row, paired) for row in parts))
        _count(positive, max(positives), sum(positives))
        _count(negative, max(0, sum(negatives) - 2 * size), min(negatives))

    _count(primary["known"] - primary["positive"], 0, coverage["complete"])
    observed = sum(row["known"] for row in parts)
    complete = 3 * coverage["complete"]
    _count(
        observed, complete + coverage["partial"], complete + 2 * (coverage["partial"] + coverage["lost"])
    )
    if not both:
        return
    if both == 1:
        options = [_single_options(row) for row in (primary, *parts)]
        require(
            any(_single_consistent(*choice) for choice in product(*options)),
            "incoherent composite loss for a single paired event",
        )
        return
    _losses(primary, parts, both, coverage["both_roots"])
    n = primary["paired"]
    if not n:
        return
    # Some paired events may be entirely unreported. Identical positive
    # and negative counts also force identical sets because of the OR rule.
    forced = coverage["complete"] - unpaired_max
    aligned = [
        part
        for part in parts
        if part["paired"] == n
        and (n == both or forced == n or primary["paired_positive"] == part["paired_positive"])
    ]
    tol = 8 * ulp(1.0)
    rate = primary["weighted_rate"]
    roots = primary["paired_roots"]
    for part in aligned:
        require(part["paired_roots"] == roots, "different root counts on the same labels")
        # Both losses use the same event and root weights. A component
        # positive implies a composite positive, with at least as high risk.
        sub_rate = part["weighted_rate"]
        positives = primary["paired_positive"] - part["paired_positive"]
        low = 1 - _upper_rate(n, n - positives, roots)
        high = _upper_rate(n, positives, roots)
        require(float(low) - tol <= rate - sub_rate <= float(high) + tol, "incompatible positive rates")
        for arm in ("first_brier", "full_brier"):
            gap = primary[arm] - part[arm]
            require(-rate - tol <= gap <= 1 - sub_rate + tol, "incoherent composite loss")
            require(primary[arm] + part[arm] <= 2 - rate + sub_rate + tol, "incoherent composite loss")
        if n == 1:
            require(
                all(a + tol >= b for a, b in zip(_single_options(primary)[0], _single_options(part)[0])),
                "incoherent composite loss for a single observed event",
            )
    if len(aligned) == len(parts):
        require(rate <= sum(row["weighted_rate"] for row in parts) + tol, "composite rate too high")
        if n == 1:
            require(
                _single_consistent(*(_single_options(row)[0] for row in (primary, *parts))),
                "incoherent composite loss for a single observed event",
            )
        elif n != both:
            _losses(primary, parts, n, roots, include_bounds=False)


def check_summary(report, *, receipt):
    """Check the public arithmetic and commitments. Authenticity and independence require review."""
    _coverage(report, receipt)
    endpoints = report["endpoints"]
    fields(endpoints, ENDPOINTS)
    for target, row in endpoints.items():
        _endpoint(target, row, report)
    _composite(endpoints, report["coverage"])
    _sealed(report)
    return report


def verify(plan, outcomes, *, receipt, nonce, report):
    """Check both the public handoff and the private inputs on the custodian's machine."""
    check_summary(report, receipt=receipt)
    rebuilt = evaluate(plan, outcomes, receipt=receipt, nonce=nonce)
    require(canonical(report) == canonical(rebuilt), "summary differs from the local records")
    return rebuilt
