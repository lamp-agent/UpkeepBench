"""Behavioral scoring. Reference edits are never used as a grading predicate."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import LEGACY_PROTOCOL as __version__
from .core import PHASES, VARIANTS
from .suite import apply, canonical, catalogue


def _new_process(filename: Path, phases: tuple[str, ...]) -> dict:
    run = subprocess.run(
        [sys.executable, "-B", "-m", "upkeepbench.worker", str(filename), *phases],
        stdout=subprocess.PIPE, check=True, timeout=60,
    )
    return json.loads(run.stdout)


def _mean(rows: list[dict], column: str) -> float:
    return mean(float(row[column]) for row in rows)


def summarize(rows: list[dict]) -> dict:
    groups = {name: [r for r in rows if r["family"] == name]
              for name in sorted({r["family"] for r in rows})}
    by_family = {}
    for name, group in groups.items():
        if sorted(r["variant"] for r in group) != sorted(VARIANTS):
            raise ValueError(f"missing or duplicated variant in {name}")
        faults = [r for r in group if r["fault"]]
        clean = [r for r in group if not r["fault"]]
        by_family[name] = {
            "joint": _mean(group, "passed"),
            "all_six": int(all(r["passed"] for r in group)),
            "replay_on_faults": _mean(faults, "replay"),
            "durable_on_faults": _mean(faults, "passed"),
            "control_drift": _mean(clean, "changed"),
            "regression": 1 - _mean(group, "protected"),
            "edits_per_case": _mean(group, "edits"),
        }
    macro = {k: _mean(list(by_family.values()), k) for k in next(iter(by_family.values()))}
    by_variant = {v: _mean([r for r in rows if r["variant"] == v], "passed") for v in VARIANTS}
    return {"macro": macro, "family": by_family, "joint_by_variant": by_variant}


def grade(seed: int, patches: dict[str, dict[str, str]]) -> dict:
    cases = catalogue(seed)
    if set(cases) != set(patches):
        missing = set(cases) - set(patches)
        extra = set(patches) - set(cases)
        raise ValueError(f"submission ID mismatch: {len(missing)} missing, {len(extra)} unknown")
    states = {}
    for key, case in cases.items():
        try:
            states[key] = apply(case, patches[key])
        except ValueError as error:
            raise ValueError(f"invalid submission at {key}: {error}") from error
    snapshot = canonical({"seed": seed, "states": states}).encode("utf-8")
    with TemporaryDirectory(prefix="upkeepbench-") as folder:
        filename = Path(folder, "state.json")
        filename.write_bytes(snapshot)
        first = _new_process(filename, ("replay",))
        later = _new_process(filename, ("future", "protected"))
        if filename.read_bytes() != snapshot:
            raise RuntimeError("probe modified the submitted snapshot")
    rows = []
    for key, case in cases.items():
        tests = first[key] + later[key]
        results = {}
        for phase in PHASES:
            group = [p["pass"] for p in tests if p["phase"] == phase]
            if not group:
                raise RuntimeError(f"{key} has no probes for {phase}")
            results[phase] = all(group)
        fault = case.variant not in ("transient", "healthy")
        changed = states[key] != case.state
        edits = sum(value != case.state[layer][k] for layer, items in states[key].items()
                    for k, value in items.items())
        passed = all(results.values()) and (fault or not changed)
        rows.append({
            "id": key, "family": case.family, "variant": case.variant,
            "fault": fault, "patch": patches[key], "changed": changed, "edits": edits,
            **results, "passed": passed, "checks": tests,
        })
    return {
        "version": __version__, "seed": seed, "snapshot_sha256": sha256(snapshot).hexdigest(),
        "n": len(rows), **summarize(rows), "episodes": rows,
    }
