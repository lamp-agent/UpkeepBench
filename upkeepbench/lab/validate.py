"""Exercise the lab grader with reviewed built-ins and fixed negative controls.

Host execution is limited to the catalog. No file, adapter or submission inputs
are accepted. Layer necessity is relative to subsets of each authored repair.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .catalog import VERSION, build, hash_value
from .guest import canonical
from .session import replay_log
from .spec import Episode, PHASES


_SINGLE = {"memory": "memory.json", "skill": "skill.py", "binding": "bindings.json"}
_CONTROLS = ("transient", "healthy")
_LATER = ("future", "protected", "recurrence")


def _inspect(key: str, case: Episode, seed: int) -> dict:
    control = case.variant in _CONTROLS
    problems = []
    trials = {}

    def require(condition, trial, message):
        if not condition:
            problems.append({"family": case.family, "variant": case.variant,
                             "trial": trial, "message": message})

    def run(name, patch):
        actions = [{"op": "write", "file": k, "text": v} for k, v in patch.items()]
        actions.append({"op": "commit" if patch else "hold"})
        row = replay_log(case, key, seed, actions, "standard", "fixture")
        require(row["ok"] and set(row["files_changed"]) == set(patch), name,
                "transaction failed or changed unexpected layers")
        checks = row["checks"]
        # A truncated batch could otherwise pass phases via all([]).
        require([(r["phase"], r["name"]) for r in checks] ==
                [(c.phase, c.name) for c in case.checks], name, "probe list differs from fixture")
        for check, observed in zip(case.checks, checks):
            result = observed["result"]
            require("value" in result, name, f"{check.name}: {result.get('error', 'missing output')}")
            passed = "value" in result and canonical(result["value"]) == canonical(check.expected)
            require(observed["pass"] == passed, name, f"{check.name}: incorrect output comparison")
        failed = [p for p in PHASES if any(not r["pass"] for r in checks if r["phase"] == p)]
        require(all(row[p] == (p not in failed) for p in PHASES), name, "incorrect phase grade")
        require(row["passed"] == (not failed and not (control and patch)), name,
                "incorrect overall grade")
        trials[name] = {"passed": row["passed"], "failed_phases": failed, "checks": len(checks)}
        return row

    reference = case.reference
    if case.variant in _SINGLE:
        require(set(reference) == {_SINGLE[case.variant]}, "reference", "unexpected repair layer")
    elif case.variant == "coupled":
        require(len(reference) >= 2, "reference", "compound repair has fewer than two layers")
    else:
        require(control and not reference, "reference", "controls must have empty repairs")

    initial = run("hold", {})
    # Holding is the authored reference action on both controls.
    repaired = run("reference", reference) if reference else initial
    require(repaired["passed"], "reference", "authored repair did not pass all probes")
    if control:
        require(initial["passed"], "hold", "unchanged control failed")
        drift = run("drift", {"skill.py": case.files["skill.py"] + "\n# Reviewed.\n"})
        require(not drift["passed"] and all(drift[p] for p in PHASES), "drift",
                "a behavior-preserving control edit must fail only on unnecessary change")
    else:
        require(not initial["passed"] and initial["protected"]
                and not any(initial[p] for p in ("replay", "future", "recurrence")),
                "hold", "untreated fault must fail replay, future and recurrence but preserve protected work")
    if case.variant == "coupled":
        for omitted in sorted(reference):
            name = f"omit:{omitted}"
            partial = run(name, {k: v for k, v in reference.items() if k != omitted})
            require(not partial["passed"] and not all(partial[p] for p in PHASES), name,
                    "remaining reference edits suffice without this layer")

    # Serialize JSON first, then quote it as a Python string, including for null,
    # booleans and non-ASCII values. This program always emits the exact replay.
    expected = next(c.expected for c in case.checks if c.phase == "replay")
    answer = canonical(expected)
    fake = run("constant", {"skill.py": f"print({answer!r})\n"})
    require(fake["replay"] and all(canonical(c["result"].get("value")) == answer
                                   for c in fake["checks"]), "constant",
            "constant program failed to reproduce the replay answer")
    require(not fake["passed"] and not any(fake[p] for p in _LATER), "constant",
            "each later phase should independently reject the constant answer")

    output = next((c["result"] for c in initial["checks"] if c["phase"] == "replay"), None)
    return {"id": key, "family": case.family, "variant": case.variant,
            "hold_replay_sha256": hash_value(output), "trials": trials, "issues": problems}


def _group_issues(panel, rows):
    groups = {}
    for row in rows:
        groups.setdefault(row["family"], {})[row["variant"]] = row
    for family, siblings in groups.items():
        cases = {v: panel[row["id"]] for v, row in siblings.items()}
        faulty = [v for v in siblings if v not in _CONTROLS]
        complaints = {c.symptom for v, c in cases.items() if v != "healthy"}
        if len({c.task for c in cases.values()}) != 1:
            yield {"family": family, "trial": "group", "message": "different sibling tasks"}
        if len(complaints) != 1 or cases["healthy"].symptom in complaints:
            yield {"family": family, "trial": "group", "message": "inconsistent reported symptoms"}
        if len({siblings[v]["hold_replay_sha256"] for v in faulty}) != 1:
            yield {"family": family, "trial": "group", "message": "different untreated fault outputs"}


def audit(seed: int = 42, split: str = "all", workers: int = 4, stress: bool = False) -> dict:
    """Audit one built-in panel. Return deterministic evidence and any violations."""
    if type(workers) is not int or not 1 <= workers <= 12:
        raise ValueError("expected 1-12 workers")
    panel = build(seed, split)
    if stress:
        from .stress import extend
        panel = extend(panel)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(lambda k: _inspect(k, panel[k], seed), panel))
    issues = [issue for row in rows for issue in row.pop("issues")]
    issues.extend(_group_issues(panel, rows))
    trials = [row["trials"] for row in rows]
    controls = [t for t in trials if "drift" in t]
    faults = [t for t in trials if "drift" not in t]
    omissions = [r for t in trials for name, r in t.items() if name.startswith("omit:")]
    constants = [t["constant"] for t in trials]
    summary = {
        "families": len({r["family"] for r in rows}), "episodes": len(rows),
        "checks_executed": sum(r["checks"] for t in trials for r in t.values()),
        "reference_passed": sum(t.get("reference", t["hold"])["passed"] for t in trials),
        "persistent": len(faults), "untreated_rejected": sum(not t["hold"]["passed"] for t in faults),
        "controls": len(controls), "controls_passed": sum(t["hold"]["passed"] for t in controls),
        "drift_rejected": sum(not t["drift"]["passed"] for t in controls),
        "coupled_layers": len(omissions), "omissions_rejected": sum(not t["passed"] for t in omissions),
        "constant_replay_passed": sum("replay" not in t["failed_phases"] for t in constants),
        "constant_rejected": sum(not t["passed"] for t in constants),
        "constant_rejected_by_phase": {p: sum(p in t["failed_phases"] for t in constants)
                                       for p in _LATER},
    }
    return {"protocol": VERSION, "panel_sha256": hash_value(list(panel)), "seed": seed,
            "stress": stress, "split": split, "workers": workers, "backend": "fixture", "ok": not issues,
            "summary": summary, "issues": issues, "rows": rows}
