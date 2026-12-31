"""Match independently verified decisions and follow the first divergence down each branch."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import KW_ONLY, dataclass, field

from ..lab.guest import canonical


@dataclass(frozen=True)
class Step:
    """Public request fingerprint and the normalized, observable action taken on it."""

    request: str
    action: dict


@dataclass(frozen=True)
class Case:
    """One checkpoint. Use a parent key only for an actual continuation."""

    key: str
    group: str
    steps: tuple[Step, ...]
    checks: dict[str, bool]
    costs: dict[str, int | None]
    _: KW_ONLY
    condition: dict = field(default_factory=dict)
    before: dict[str, str] = field(default_factory=dict)
    after: dict[str, str] = field(default_factory=dict)
    target: dict[str, str] = field(default_factory=dict)
    parent: str | None = None
    committed: bool = True
    diagnostic: bool = False
    passive: bool = False
    evidence: str | None = None


@dataclass(frozen=True)
class Run:
    """Verified results with fixed evaluation conditions separate from controller identity."""

    study: str
    protocol: str
    budget: dict
    panel: dict
    environment: dict
    actor: dict
    cases: tuple[Case, ...]


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _validate(row):
    if not isinstance(row, Case) or not _text(row.key) or not _text(row.group):
        raise ValueError("missing occurrence key or group")
    if (
        type(row.committed) is not bool
        or type(row.diagnostic) is not bool
        or type(row.passive) is not bool
        or (row.passive and (row.parent is None or not row.committed))
        or (row.parent is not None and not _text(row.parent))
        or (row.evidence is not None and not _text(row.evidence))
        or not isinstance(row.steps, (list, tuple))
        or row.passive != (not row.steps)
        or not all(
            isinstance(s, Step) and _text(s.request) and isinstance(s.action, dict) and s.action
            for s in row.steps
        )
    ):
        raise ValueError(f"invalid decision path at {row.key}")
    for obj in (row.checks, row.costs, row.condition, row.before, row.after, row.target):
        if not isinstance(obj, dict) or not all(_text(k) for k in obj):
            raise ValueError(f"invalid field names at {row.key}")
    if "passed" not in row.checks or any(type(v) is not bool for v in row.checks.values()):
        raise ValueError(f"invalid checks at {row.key}")
    if any(v is not None and (type(v) is not int or v < 0) for v in row.costs.values()):
        raise ValueError(f"invalid costs at {row.key}")
    if (
        row.target.keys() != row.before.keys()
        or row.target.keys() != row.after.keys()
        or any(not isinstance(v, str) for d in (row.before, row.after, row.target) for v in d.values())
    ):
        raise ValueError(f"invalid setting values at {row.key}")


def _index(run):
    if not isinstance(run, Run) or not _text(run.study) or not _text(run.protocol):
        raise ValueError("missing study or protocol")
    for name in ("budget", "panel", "environment", "actor"):
        obj = getattr(run, name)
        if not isinstance(obj, dict) or not obj:
            raise ValueError(f"missing {name}")
    if not isinstance(run.cases, (list, tuple)) or not run.cases:
        raise ValueError("empty or invalid panel")
    index = {}
    for row in run.cases:
        _validate(row)
        if row.key in index:
            raise ValueError("duplicate occurrence")
        index[row.key] = row
    return index


def _side(row):
    damaged, wrong_writes = [], []
    if row.committed:
        for role, target in sorted(row.target.items()):
            if row.after[role] != target:
                if row.before[role] == target:
                    damaged.append(role)
                if row.after[role] != row.before[role]:
                    wrong_writes.append(role)
    return {
        "checks": row.checks,
        "costs": row.costs,
        "before": row.before,
        "after": row.after,
        "damaged": damaged,
        "wrong_writes": wrong_writes,
        "steps": [{"request": s.request, "action": s.action} for s in row.steps],
    }


def _subtract(new, old):
    return {k: new[k] - old[k] if new[k] is not None and old[k] is not None else None for k in old}


def _match(a, b, parent):
    for field_name in ("group", "condition", "target", "parent", "committed", "diagnostic", "passive"):
        if canonical(getattr(a, field_name)) != canonical(getattr(b, field_name)):
            raise ValueError(f"different {field_name} at {a.key}")
    if a.costs.keys() != b.costs.keys() or a.checks.keys() != b.checks.keys():
        raise ValueError(f"different measures at {a.key}")
    # The same policy decision must have seen the same packet until the first fork.
    origin = parent["first_divergence"] if parent else None
    same_start = (
        a.before == b.before
        and a.evidence == b.evidence
        and (a.passive or a.steps[0].request == b.steps[0].request)
    )
    if not same_start and origin is None:
        raise ValueError(f"different starting evidence at {a.key}")
    if origin is None:
        for turn, (x, y) in enumerate(zip(a.steps, b.steps), 1):
            if x.request != y.request:
                raise ValueError(f"unexplained observation change at {a.key}, turn {turn}")
            if canonical(x.action) != canonical(y.action):
                origin = {"key": a.key, "turn": turn}
                break
        if origin is None and len(a.steps) != len(b.steps):
            raise ValueError(f"unexplained length change at {a.key}")
    lost = sorted(k for k in a.checks if a.checks[k] and not b.checks[k])
    gained = sorted(k for k in b.checks if b.checks[k] and not a.checks[k])
    changed = sorted(k for k in a.target if a.after[k] != b.after[k])
    lost_fields = [k for k in changed if a.after[k] == a.target[k]]
    fixed_fields = [k for k in changed if b.after[k] == a.target[k]]
    old, new = _side(a), _side(b)
    result = parent["first_result_change"] if parent else None
    if result is None and (
        lost
        or gained
        or changed
        or old["damaged"] != new["damaged"]
        or old["wrong_writes"] != new["wrong_writes"]
    ):
        result = a.key
    bad = sorted(set(new["wrong_writes"]) - set(old["wrong_writes"]))
    damage = sorted(set(new["damaged"]) - set(old["damaged"]))
    passed = a.checks["passed"], b.checks["passed"]
    outcome = {
        (True, True): "both",
        (False, False): "neither",
        (True, False): "lost",
        (False, True): "gained",
    }[passed]
    return {
        "group": a.group,
        "condition": a.condition,
        "parent": a.parent,
        "committed": a.committed,
        "diagnostic": a.diagnostic or not a.committed,
        "passive": a.passive,
        "target": a.target,
        "base": old,
        "candidate": new,
        "same_start": same_start,
        "same_requests": [s.request for s in a.steps] == [s.request for s in b.steps],
        "first_divergence": origin,
        "first_result_change": result,
        "outcome": outcome,
        "lost_checks": lost,
        "gained_checks": gained,
        "changed_fields": changed,
        "lost_fields": lost_fields,
        "fixed_fields": fixed_fields,
        "new_damage": damage,
        "avoided_damage": sorted(set(old["damaged"]) - set(new["damaged"])),
        "new_wrong_writes": bad,
        "cost_delta": _subtract(b.costs, a.costs),
        "regression": a.committed and not a.diagnostic and bool(lost or lost_fields or damage or bad),
    }


def _summary(rows):
    def total(side):
        amounts = defaultdict(list)
        for row in rows:
            for key, value in row[side]["costs"].items():
                amounts[key].append(value)
        return {
            key: sum(vals) if len(vals) == len(rows) and None not in vals else None
            for key, vals in amounts.items()
        }

    base, candidate = total("base"), total("candidate")
    return {
        "cases": len(rows),
        "passive": sum(r["passive"] for r in rows),
        **{k: sum(r["outcome"] == k for r in rows) for k in ("both", "lost", "gained", "neither")},
        "regressions": sum(r["regression"] for r in rows),
        "changed_starts": sum(not r["same_start"] for r in rows),
        "new_damage": sum(len(r["new_damage"]) for r in rows),
        "avoided_damage": sum(len(r["avoided_damage"]) for r in rows),
        "new_wrong_writes": sum(len(r["new_wrong_writes"]) for r in rows),
        "costs": {"base": base, "candidate": candidate, "delta": _subtract(candidate, base)},
    }


def pair_runs(base: Run, candidate: Run) -> dict:
    """Compare complete panels. Raise ValueError for any unpaired or incompatible input."""
    left, right = _index(base), _index(candidate)
    common = {}
    for attr in ("study", "protocol", "budget", "panel", "environment"):
        common[attr] = getattr(base, attr)
        if canonical(common[attr]) != canonical(getattr(candidate, attr)):
            raise ValueError(f"different {attr}")
    if left.keys() != right.keys():
        raise ValueError("different occurrence sets")
    cases = {}
    groups = defaultdict(list)
    # Resolve parents without relying on submission order or recursion depth.
    for key in sorted(left):
        chain, seen = [], set()
        while key is not None and key not in cases:
            if key in seen or key not in left:
                raise ValueError("missing or cyclic parent")
            chain.append(key)
            seen.add(key)
            key = left[key].parent
        for key in reversed(chain):
            parent = cases.get(left[key].parent)
            if parent and not parent["committed"]:
                raise ValueError("uncommitted control cannot have a continuation")
            if parent and parent["diagnostic"] != (left[key].diagnostic or not left[key].committed):
                raise ValueError("a continuation changed its diagnostic status")
            row = _match(left[key], right[key], parent)
            cases[key] = row
            groups[row["group"]].append(row)

    summary = _summary([r for r in cases.values() if not r["diagnostic"]])
    if not summary["cases"]:
        raise ValueError("no committed cases")
    return {
        "schema": "upkeepbench.compare/1",
        **common,
        "actors": {"base": base.actor, "candidate": candidate.actor},
        "status": "regression" if summary["regressions"] else "clear",
        "summary": summary,
        "diagnostics": _summary([r for r in cases.values() if r["diagnostic"]]),
        "groups": {k: _summary(rows) for k, rows in groups.items()},
        "cases": cases,
    }
