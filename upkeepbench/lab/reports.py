"""Check exported trial reports against the installed evaluation panel."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from .catalog import VERSION, build, hash_value
from .experiment import checks_hash
from .guest import canonical, parse
from .spec import PHASES
from .stats import compare, summarize


def manifest(seed=42, split="all", stress=False):
    panel = build(seed, split)
    if stress:
        from .stress import extend
        panel = extend(panel)
    phases = Counter(c.phase for ep in panel.values() for c in ep.checks)
    return {
        "protocol": VERSION, "seed": seed, "split": split, "stress": stress,
        "families": sorted({e.family for e in panel.values()}), "episodes": len(panel),
        "checks": sum(phases.values()), "by_phase": dict(phases),
        "panel_sha256": hash_value(list(panel)), "checks_sha256": checks_hash(panel),
    }


def load_checked(path: Path) -> dict:
    """Detect missing cells and inconsistent outcomes. Does not attest execution."""
    data = parse(path.read_bytes())
    if not isinstance(data, dict) or data.get("protocol") != VERSION:
        raise ValueError("unsupported protocol")
    panel = build(data["seed"], data["split"])
    if data.get("stress", False):
        from .stress import extend
        panel = extend(panel)
    ids = {r["id"] for r in data["rows"]}
    if ids != panel.keys() or data["panel_sha256"] != hash_value(list(panel)):
        raise ValueError("report coverage or panel digest mismatch")
    digest = checks_hash(panel)
    # First development controls predate the optional stress probes.
    if "checks_sha256" not in data and not data.get("stress"):
        data.update(checks_sha256=digest, stress=False)
    if data["checks_sha256"] != digest:
        raise ValueError("probe digest mismatch")
    for r in data["rows"]:
        case = panel[r["id"]]
        if (case.family, case.variant, data["seed"]) != (r["family"], r["variant"], r["seed"]):
            raise ValueError("episode labels do not match the installed panel")
        if len(r["checks"]) != len(case.checks) or r["steps"] != len(r["history"]):
            raise ValueError("missing trial or action")
        for result, check in zip(r["checks"], case.checks):
            value = result["result"]
            correct = "value" in value and canonical(value["value"]) == canonical(check.expected)
            if (result["name"] != check.name or result["phase"] != check.phase
                    or canonical(result["expected"]) != canonical(check.expected)
                    or result["pass"] is not correct):
                raise ValueError("inconsistent probe record")
        for phase in PHASES:
            if r[phase] is not all(c["pass"] for c in r["checks"] if c["phase"] == phase):
                raise ValueError("inconsistent phase")
    data["summary"] = summarize(data["rows"])
    return data


def paired(left: Path, right: Path) -> dict:
    a, b = load_checked(left), load_checked(right)
    if a["checks_sha256"] != b["checks_sha256"]:
        raise ValueError("different check sets, compare on a common battery")
    meta = ("policy", "source", "mode", "backend", "image")
    return {
        "protocol": VERSION, "panel_sha256": a["panel_sha256"], "checks_sha256": a["checks_sha256"],
        "conditions": [{k: doc[k] for k in meta} for doc in (a, b)],
        **compare(a["rows"], b["rows"]),
    }
