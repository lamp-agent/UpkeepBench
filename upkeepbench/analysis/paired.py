"""Equal-weight paired estimates with an optional bootstrap over declared independent roots."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import fsum
from random import Random

# A reporting policy for this project. Size alone cannot establish independence.
MIN_ROOTS = 20
DRAWS = 5000
CELLS = ("neither", "left_only", "right_only", "both")


@dataclass(frozen=True, slots=True, kw_only=True)
class Pair:
    """One matched binary outcome. Each identifier is local to its parent in the hierarchy."""

    root: str
    workflow: str
    start: str
    left: bool
    right: bool
    branch: str = "main"
    repeat: str = "first"

    def __post_init__(self):
        for name in ("root", "workflow", "start", "branch", "repeat"):
            label = getattr(self, name)
            if (
                not isinstance(label, str)
                or not label
                or label != label.strip()
                or not label.isprintable()
            ):
                raise ValueError(f"expected a nonempty printable {name} without surrounding whitespace")
        if type(self.left) is not bool or type(self.right) is not bool:
            raise ValueError("both outcomes must be booleans")

    @property
    def cell(self):
        return CELLS[int(self.left) + 2 * int(self.right)]


def _index(rows):
    """Build a tree, rejecting duplicate measurements before they can change weights."""
    tree = {}
    observed = Counter()
    for row in rows:
        if not isinstance(row, Pair):
            raise ValueError("expected Pair objects")
        node = tree
        for key in (row.root, row.workflow, row.start, row.branch):
            node = node.setdefault(key, {})
        if row.repeat in node:
            raise ValueError("duplicate repeat within the same branch")
        node[row.repeat] = row
        observed[row.cell] += 1
    if not tree:
        raise ValueError("no matched outcomes")
    return tree, {key: observed[key] for key in CELLS}


def _mean(cells):
    # Keep rational arithmetic until serialization, including signs very close to zero.
    return {k: sum(row[k] for row in cells) / len(cells) for k in CELLS}


def _estimate(tree):
    totals = Counter()
    repeats = Counter()
    sizes = []

    def average(node, depth):
        totals[("workflows", "starts", "branches", "observations")[depth]] += len(node)
        if depth < 3:
            return _mean([average(child, depth + 1) for child in node.values()])
        samples = list(node.values())
        sizes.append(len(samples))
        counts = Counter(p.cell for p in samples)
        if len(samples) > 1:
            repeats["replicated_branches"] += 1
            repeats["pair_changed"] += len(counts) > 1
            repeats["left_changed"] += len({p.left for p in samples}) > 1
            repeats["right_changed"] += len({p.right for p in samples}) > 1
            repeats["reversed"] += "left_only" in counts and "right_only" in counts
        return {key: Fraction(counts[key], len(samples)) for key in CELLS}

    roots = {k: average(tree[k], 0) for k in sorted(tree)}
    diagnostics = {
        "min_per_branch": min(sizes),
        "max_per_branch": max(sizes),
        **{
            k: repeats[k]
            for k in ("replicated_branches", "pair_changed", "left_changed", "right_changed", "reversed")
        },
    }
    return roots, {"roots": len(roots), **totals}, diagnostics


def _sensitivity(deltas, delta):
    if len(deltas) < 2:
        return None
    total = sum(deltas.values())
    others = {root: (total - value) / (len(deltas) - 1) for root, value in deltas.items()}
    return {
        "without": {root: float(x) for root, x in others.items()},
        "min": float(min(others.values())),
        "max": float(max(others.values())),
        "reversals": sum(x * delta < 0 for x in others.values()),
        "ties": sum(x == 0 for x in others.values()),
    }


def _bootstrap(deltas, seed):
    # Each draw keeps all descendants of a root together, including both arms.
    values = [float(x) for x in deltas.values()]
    rng = Random(seed)
    n = len(values)
    estimates = sorted(fsum(rng.choice(values) for _ in range(n)) / n for _ in range(DRAWS))

    def percentile(per_mille):
        index, fraction = divmod((DRAWS - 1) * per_mille, 1000)
        return (estimates[index] * (1000 - fraction) + estimates[index + 1] * fraction) / 1000

    return [percentile(25), percentile(975)]


def _inference(deltas, independence, seed):
    info = {
        "minimum_roots": MIN_ROOTS,
        "independence": independence,
        "interval": None,
    }
    if independence is None:
        return {**info, "reason": "independence_not_declared"}
    if len(deltas) < MIN_ROOTS:
        return {**info, "reason": "too_few_roots"}
    if len(set(deltas.values())) == 1:
        return {**info, "reason": "constant_root_deltas"}
    return {
        **info,
        "reason": "independence_declared",
        "method": "root_percentile_bootstrap",
        "draws": DRAWS,
        "seed": seed,
        "level": 0.95,
        "interval": _bootstrap(deltas, seed),
    }


def analyze(rows: Iterable[Pair], *, independence: str | None = None, seed: int = 2200) -> dict:
    """Return a JSON-ready summary of one binary contrast. Positive delta favors the right.

    Each child shares its parent's weight equally. By default all results are descriptive.
    Supply an explicit sampling rationale only for genuinely independent, exchangeable roots.
    """
    if independence is not None and (not isinstance(independence, str) or not independence.strip()):
        raise ValueError("provide an independence rationale or omit it")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    tree, observed = _index(rows)
    roots, groups, repeats = _estimate(tree)
    overall = _mean(list(roots.values()))
    delta = overall["right_only"] - overall["left_only"]
    deltas = {root: row["right_only"] - row["left_only"] for root, row in roots.items()}
    pooled = Fraction(observed["right_only"] - observed["left_only"], groups["observations"])
    return {
        "groups": groups,
        "observed": observed,
        "weights": {k: float(x) for k, x in overall.items()},
        "left": float(overall["both"] + overall["left_only"]),
        "right": float(overall["both"] + overall["right_only"]),
        "delta": float(delta),
        "root_deltas": {root: float(value) for root, value in deltas.items()},
        "direction": {
            "positive": sum(x > 0 for x in deltas.values()),
            "negative": sum(x < 0 for x in deltas.values()),
            "zero": sum(x == 0 for x in deltas.values()),
            "pooled_delta": float(pooled),
            "pooled_reversal": pooled * delta < 0,
        },
        "repeats": repeats,
        "leave_one_out": _sensitivity(deltas, delta),
        "inference": _inference(deltas, independence, seed),
    }
