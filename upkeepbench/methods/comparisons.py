"""Workflow-paired treatment contrasts. Four branches share a prefix and are not replicates."""
from __future__ import annotations

from collections import Counter


def pair(left, right):
    def paths(row):
        return {(p["approved"], p["loss"]): p for p in row["paths"]}

    a, b = paths(left), paths(right)
    keys = {(choice, lost) for choice in (True, False) for lost in (True, False)}
    if (set(a) != keys or set(b) != keys or len(left["paths"]) != 4 or len(right["paths"]) != 4
            or (left["family"], left["seed"]) != (right["family"], right["seed"])):
        raise ValueError("misaligned workflow or branches")
    tally = Counter()
    reasons = []
    for branch in sorted(keys):
        x, y = a[branch], b[branch]
        tally["both" if x["strict"] and y["strict"] else "worsened" if x["strict"]
              else "improved" if y["strict"] else "neither"] += 1
        if x["strict"] != y["strict"]:
            reasons.append(dict(approved=branch[0], loss=branch[1], left=x["error"], right=y["error"]))
    return dict(family=left["family"], improved=tally["improved"], worsened=tally["worsened"],
                both=tally["both"], neither=tally["neither"],
                delta=(tally["improved"] - tally["worsened"]) / 4, changes=reasons)


def contrast(rows, before, after):
    def index(label):
        group = [r for r in rows if r["policy"] == label]
        result = {r["family"]: r for r in group}
        if len(result) != len(group):
            raise ValueError("duplicate workflow")
        return result

    a, b = index(before), index(after)
    if len(a) < 2 or a.keys() != b.keys():
        raise ValueError("need paired workflow clusters")
    pairs = [pair(a[k], b[k]) for k in sorted(a)]
    total = sum(p["delta"] for p in pairs)
    omitted = {p["family"]: (total - p["delta"]) / (len(pairs) - 1) for p in pairs}
    counts = {k: sum(p[k] for p in pairs) for k in ("improved", "worsened", "both", "neither")}
    return dict(before=before, after=after, **counts, delta=total / len(pairs),
                positive=sum(p["delta"] > 0 for p in pairs), negative=sum(p["delta"] < 0 for p in pairs),
                ties=sum(p["delta"] == 0 for p in pairs), pairs=pairs, leave_one_out=omitted)


def analyze(rows, labels):
    result = {}
    for name in labels:
        target = name + "-selective"
        system = contrast(rows, name, target)
        scope = contrast(rows, name + "-whole", target)
        if any(not c["loss"] for p in scope["pairs"] for c in p["changes"]):
            raise ValueError("restore intervention leaked into sham paths")
        result[name] = dict(system=system, scope=scope)
    return result
