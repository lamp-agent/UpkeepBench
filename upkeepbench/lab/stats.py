"""Workflow-level inference for complete, paired lab panels. Standard library only."""
from __future__ import annotations

from collections import Counter, defaultdict
from math import fsum
from random import Random
from statistics import fmean

from .spec import LAYERS, PHASES, VARIANTS
from .session import MAX_STEPS, MAX_PREVIEWS

_CONTROLS = frozenset(("transient", "healthy"))
_COUNTS = ("edits", "steps", "previews")
_BOOT_SEED = 20261212
_DRAWS = 5000


def _validate(rows: list[dict]) -> dict[str, list[dict]]:
    """Allow extra trace fields. Reject partial panels before calculating any rate."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty list of episode rows")
    groups = defaultdict(list)
    ids, cells, seeds = set(), set(), set()
    for index, r in enumerate(rows):
        if not isinstance(r, dict):
            raise ValueError(f"row {index} must be a dictionary")
        for key in ("id", "family", "variant"):
            if not isinstance(r.get(key), str) or not r[key].strip():
                raise ValueError(f"row {index} needs a nonempty {key}")
        if r["variant"] not in VARIANTS:
            raise ValueError(f"unknown variant in row {index}")
        if type(r.get("seed")) is not int:
            raise ValueError(f"row {index} needs an integer seed")
        for key in _COUNTS:
            if type(r.get(key)) is not int or r[key] < 0:
                raise ValueError(f"row {index} needs a nonnegative integer {key}")
        for key in (*PHASES, "changed", "ok", "passed"):
            if type(r.get(key)) is not bool:
                raise ValueError(f"row {index} needs a boolean {key}")
        if (r["steps"] > MAX_STEPS or (r["ok"] and r["steps"] < 1)
                or r["previews"] > min(r["steps"], MAX_PREVIEWS)
                or r["edits"] > len(LAYERS) or r["changed"] != bool(r["edits"])):
            raise ValueError(f"inconsistent budget or edit count in row {index}")
        expected = (r["ok"] and all(r[p] for p in PHASES)
                    and (r["variant"] not in _CONTROLS or not r["changed"]))
        if r["passed"] != expected:
            raise ValueError(f"inconsistent passed flag in row {index}")
        if r["id"] in ids:
            raise ValueError(f"duplicate id {r['id']!r}")
        cell = (r["family"], r["seed"], r["variant"])
        if cell in cells:
            raise ValueError(f"duplicate variant for {cell!r}")
        ids.add(r["id"])
        cells.add(cell)
        seeds.add(r["seed"])
        groups[r["family"]].append(r)
    for name in sorted(groups):
        for seed in sorted(seeds):
            missing = [v for v in VARIANTS if (name, seed, v) not in cells]
            if missing:
                raise ValueError(f"missing variants for family {name!r}, seed {seed}: {missing}")
    return {name: groups[name] for name in sorted(groups)}


def _denominators(rows: list[dict]) -> dict:
    n = len(rows)
    panels = n // len(VARIANTS)
    controls = panels * len(_CONTROLS)
    return {
        "families": len({r["family"] for r in rows}),
        "seeds": len({r["seed"] for r in rows}),
        "panels": panels, "per_variant": panels,
        "episodes": n, "faults": n - controls, "controls": controls,
    }


def _family_metrics(rows: list[dict]) -> dict[str, float]:
    faults = [r for r in rows if r["variant"] not in _CONTROLS]
    controls = [r for r in rows if r["variant"] in _CONTROLS]
    panels = len(rows) // len(VARIANTS)
    failed_panels = {r["seed"] for r in rows if not r["passed"]}
    # A failed protocol earns no success credit. Raw final-state harms remain
    # observable, including changes left behind after a protocol failure.
    return {
        "durable": fmean(r["passed"] for r in faults),
        "joint": fmean(r["passed"] for r in rows),
        "all6": (panels - len(failed_panels)) / panels,
        **{p: fmean(r["ok"] and r[p] for r in faults)
           for p in ("replay", "future", "recurrence")},
        "control_drift": fmean(r["changed"] for r in controls),
        "regression": fmean(not r["protected"] for r in rows),
        "ok_rate": fmean(r["ok"] for r in rows),
        **{k: fmean(r[k] for r in rows) for k in _COUNTS},
    }


def _variant_metrics(rows: list[dict]) -> dict:
    return {
        "n": len(rows),
        "joint": fmean(r["passed"] for r in rows),
        "ok_rate": fmean(r["ok"] for r in rows),
        "changed": fmean(r["changed"] for r in rows),
        "regression": fmean(not r["protected"] for r in rows),
        **{p: fmean(r["ok"] and r[p] for r in rows)
           for p in ("replay", "future", "recurrence")},
        **{k: fmean(r[k] for r in rows) for k in _COUNTS},
    }


def _macro(families: list[dict]) -> dict:
    return {k: fmean(row[k] for row in families) for k in families[0]}


def _intervals(families: list[dict]) -> dict[str, list[float]]:
    """Draw whole families, sharing draw indices across all metrics."""
    n = len(families)
    rng = Random(_BOOT_SEED)
    columns = {k: [row[k] for row in families] for k in families[0]}
    draws = {k: [] for k in columns}
    if n == 1:
        return {k: [v[0], v[0]] for k, v in columns.items()}
    for _ in range(_DRAWS):
        indices = rng.choices(range(n), k=n)
        for key, values in columns.items():
            draws[key].append(fsum(values[i] for i in indices) / n)
    # Nearest-rank percentile intervals. _DRAWS is a multiple of 40.
    for samples in draws.values():
        samples.sort()
    return {k: [v[_DRAWS // 40 - 1], v[39 * _DRAWS // 40 - 1]] for k, v in draws.items()}


def _inference(n: int) -> dict:
    warning = None
    if n == 1:
        warning = "One family. The interval collapses to the estimate and cannot show transfer."
    elif n < 6:
        warning = "Few families. Intervals are descriptive and the two-sided test cannot reach 0.05."
    return {
        "unit": "family", "method": "percentile cluster bootstrap",
        "draws": _DRAWS, "seed": _BOOT_SEED, "warning": warning,
    }


def summarize(rows: list[dict]) -> dict:
    """Report equal-weight family means, variant diagnostics and cluster intervals."""
    groups = _validate(rows)
    families = {name: _family_metrics(group) for name, group in groups.items()}
    values = list(families.values())
    return {
        "n": len(rows), "denominators": _denominators(rows), "macro": _macro(values),
        "family": families,
        "variant": {v: _variant_metrics([r for r in rows if r["variant"] == v])
                    for v in VARIANTS},
        "ci95": _intervals(values), "inference": _inference(len(groups)),
    }


def _exact_p(differences: list[int]) -> float:
    """Two-sided paired sign flips, with integer totals and inclusive ties."""
    observed = abs(sum(differences))
    if not observed:
        return 1.0
    distribution = Counter({0: 1})
    for diff in differences:
        if not diff:
            continue  # Tied families multiply both counts by the same factor.
        updated = Counter()
        for total, count in distribution.items():
            updated[total + diff] += count
            updated[total - diff] += count
        distribution = updated
    extreme = sum(count for total, count in distribution.items() if abs(total) >= observed)
    return extreme / sum(distribution.values())


def compare(left: list[dict], right: list[dict]) -> dict:
    """Compare two matched panels. All differences are left minus right."""
    a, b = _validate(left), _validate(right)
    identity_a = {r["id"]: (r["family"], r["seed"], r["variant"]) for r in left}
    identity_b = {r["id"]: (r["family"], r["seed"], r["variant"]) for r in right}
    if identity_a != identity_b:
        raise ValueError("paired episode ID or family/seed/variant mismatch")
    x, y, delta, counts = [], [], [], []
    for name in a:
        first, second = _family_metrics(a[name]), _family_metrics(b[name])
        x.append(first)
        y.append(second)
        delta.append({k: first[k] - second[k] for k in first})
        # The rectangular panel gives all families the same fault denominator.
        # Count differences therefore preserve the exact ordering of test statistics.
        counts.append(sum(r["passed"] for r in a[name] if r["variant"] not in _CONTROLS)
                      - sum(r["passed"] for r in b[name] if r["variant"] not in _CONTROLS))
    info = _inference(len(a))
    info.update({
        "paired": True, "contrast": "left - right", "primary": "durable",
        "test": "exact two-sided family sign flip",
        "nonzero_families": sum(d != 0 for d in counts),
    })
    if not info["warning"] and info["nonzero_families"] < 6:
        info["warning"] = "Too few nonzero family differences for a two-sided p-value below 0.05."
    return {
        "n": len(left), "denominators": _denominators(left),
        "left": _macro(x), "right": _macro(y), "delta": _macro(delta),
        "ci95": _intervals(delta), "p_value": _exact_p(counts), "inference": info,
    }
