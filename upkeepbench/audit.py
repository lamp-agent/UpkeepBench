"""Measure how often a minimally edited replay solution fails later checks."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json

from .suite import apply, catalogue, candidates


def audit(seed: int) -> dict:
    rows = []
    for case in catalogue(seed).values():
        if case.variant in {"transient", "healthy"}:
            continue
        passed = []
        for patch in candidates(case):
            if passed and len(patch) > passed[0]["edits"]:
                break
            state = apply(case, patch)
            failures = {p.phase for p in case.probes if p.run(deepcopy(state)) != p.expected}
            if "replay" not in failures:
                passed.append({"edits": len(patch), "durable": not failures})
        if not passed:
            raise ValueError("no replay solution")
        rows.append({
            "family": case.family, "variant": case.variant,
            "minimum_edits": passed[0]["edits"], "solutions": len(passed),
            "durable_solutions": sum(x["durable"] for x in passed),
            "first_durable": passed[0]["durable"],
        })
    return {
        "seed": seed, "episodes": len(rows),
        "none_durable": sum(r["durable_solutions"] == 0 for r in rows),
        "all_durable": sum(r["durable_solutions"] == r["solutions"] for r in rows),
        "mixed": sum(0 < r["durable_solutions"] < r["solutions"] for r in rows),
        "first_durable": sum(r["first_durable"] for r in rows),
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(json.dumps(audit(args.seed), indent=2))
