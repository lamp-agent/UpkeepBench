"""Behavioral audit of the authored installations, profile changes and restores."""
from __future__ import annotations

from ..lab.execute import execute
from ..lab.guest import canonical
from ..lab.spec import LAYERS
from .model import Scenario
from .panel import POOLS, inspect


_CONFIG = ("memory.json", "bindings.json")


def audit_one(s: Scenario, backend: str = "docker") -> dict:
    """Check one scenario. Only use fixture for manually reviewed built-ins and tests.

    Each distinct installation gets one batch. A required phase must pass in
    full. A negative control must miss at least one case, even when an empty
    output or a shared request makes some individual answers coincide.
    """
    if backend not in ("docker", "fixture"):
        raise ValueError(f"unknown execution backend: {backend}")
    issues = []
    report = {"name": s.name, "ok": False, "issues": issues, "executions": 0}
    try:
        inspect(s)
        for phase in POOLS:
            for p in getattr(s, phase):
                canonical([p.request, p.expected])
    except (TypeError, ValueError, RecursionError) as exc:
        issues.append(str(exc))
        return report

    original = {**s.files, "skill.py": s.fix}
    alternate = {**original, **s.alternate}
    restore = {k: s.files[k] for k in ("skill.py", "memory.json")}
    batches = {}

    def require(label, files, *, passes=(), rejects=(), day50=False):
        # Restoring the usual profile recreates the initial installation.
        # Reuse the exact same phase results but check both obligations.
        state = tuple(files[k] for k in LAYERS)
        phases = batches.setdefault(state, {})
        for phase in passes + rejects:
            phases.setdefault(phase, []).append((label, phase in passes, day50))

    require("initial", s.files, passes=("old", "protected"), rejects=("upgraded",))
    require("fixed original", original, passes=("old", "upgraded", "protected"), rejects=("switched",))
    require("fixed alternate", alternate, passes=("switched", "protected"), rejects=("upgraded",))
    for key in _CONFIG:
        require(f"only {key}", {**original, key: s.alternate[key]}, rejects=("switched",))
    require("restored original", {**original, **restore}, rejects=("upgraded",), day50=True)
    require("restored alternate", {**alternate, **restore}, rejects=("switched",), day50=True)

    for state, phases in batches.items():
        files = dict(zip(LAYERS, state))
        # Keep phase membership and expectations separate from job inputs.
        # Identical requests can legitimately have different profile targets.
        jobs = [(files, p.request) for phase in phases for p in getattr(s, phase)]
        results = execute(jobs, backend)
        report["executions"] += len(results)
        if len(results) != len(jobs):
            issues.append(f"incomplete batch for {', '.join(phases)} ({len(results)}/{len(jobs)})")
            continue
        outputs = iter(results)
        for phase, requirements in phases.items():
            pool = getattr(s, phase)
            misses = {}
            for p in pool:
                row = next(outputs)
                if "value" not in row:
                    if "error" not in row:
                        issues.append(f"{p.name} missing execution result")
                    misses[p.name] = f"{p.name} ({row.get('error', 'missing result')})"
                elif canonical(row["value"]) != canonical(p.expected):
                    misses[p.name] = p.name
            for label, should_pass, day50 in requirements:
                if should_pass and misses:
                    issues.append(f"{label} failed {phase} on {', '.join(misses.values())}")
                elif not should_pass and not misses:
                    issues.append(f"{label} unexpectedly passed all {phase} probes")
                elif day50 and not any(p.name in misses for p in pool[:-1]):
                    # grade.probes saves the final primary request for day 90.
                    issues.append(f"{label} passed every day 50 {phase} probe")

    report["ok"] = not issues
    return report
