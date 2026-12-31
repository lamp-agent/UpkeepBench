"""Trace each public maintenance input through the historical and later component checks."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from ..fieldchecks import hermes, openclaw
from ..incidents import candidate, snapshot, study
from ..lab.catalog import hash_value
from ..lab.guest import canonical

HISTORY = "studies/incidents-v0.12"
LATER = "studies/fieldchecks"
SOURCES = "upkeepbench/incidents"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def revision(repo, sha):
    return {"commit": sha, "url": f"https://github.com/{repo}/commit/{sha}"}


def _supplements():
    # Recompute both projections from their raw records. Neither check runs upstream software.
    claw = openclaw.check()
    extra = {}
    for name, cases in claw["projections"].items():
        for key, observed in cases.items():
            extra[name, key] = (
                observed,
                f"{LATER}/openclaw/observations.json#/record/observations/{name}/{key}",
                "shared_fields",
            )

    for path, observed in hermes.check().items():
        kind, key = path.split("/")
        extra["hermes-" + kind, key] = (
            observed,
            f"{LATER}/hermes/observations.json#/conditions/{kind}~1{key}",
            "cold_read" if kind == "cron" else "restart_and_repeat",
        )
    return extra


def _attempt(mode, item, design, later, sha):
    name = item.name
    evidence = later[mode][name]
    report = candidate.assess({name: item}, design, {name: evidence}, sha)
    return report["results"][name]["conditions"]


def _condition(name, position, case, ledger, attempts, extra):
    key = case["id"]
    observed = {}
    for side in ("before", "after"):
        index, value = ledger[name, key, side]
        observed[side] = f"{HISTORY}/ledger.json#/observations/{index}/observed"
        target = case["expected"]
        if side == "before":
            target = {**target, **case.get("symptom", {})}
        require(canonical(value) == canonical(target), "historical evidence and specification differ")

    later = {}
    for mode, result in attempts.items():
        later[mode] = {
            "status": result[key]["status"],
            "record": f"{HISTORY}/snapshot.json#/{mode}/{name}/conditions/{key}",
        }
    available = _status(later) != "incomplete"
    supplement = None
    if (name, key) in extra:
        projection, record, scope = extra.pop((name, key))
        require(canonical(projection) == canonical(case["expected"]), "different projected fields")
        supplement = {
            "record": record,
            "scope": scope,
            "overlap": "repeat" if available else "previously_incomplete",
            "matches_expected_fields": True,
        }

    return {
        "kind": case["kind"],
        "specification": f"{SOURCES}/cases/{name}.json#/cases/{position}",
        "input_digest": hash_value(case["input"]),
        "observations": observed,
        "snapshot": later,
        "supplement": supplement,
    }


def _context(name, repo, sha):
    if name != "mem0-reset":
        return None
    base = f"https://github.com/{repo}"
    links = {
        "change": f"{base}/pull/5541",
        "caller": f"{base}/blob/{sha}/mem0/memory/main.py#L2155-L2157",
        "test": f"{base}/blob/{sha}/tests/memory/test_storage.py#L284-L301",
    }
    evidence = Path(HISTORY, "README.md").read_text(encoding="utf8")
    require(all(link in evidence for link in links.values()), "missing lifecycle context")
    return {
        "source_review": links,
        "interpretation": "The probe reuses the manager after reset. The later caller replaces it.",
        "current_public_client_regression": None,
    }


def inventory():
    items, design, historical, scores = study.load()
    plan, adapted, later = snapshot.check(items, design)
    extra = _supplements()
    ledger = {
        (v["incident"], v["condition"], v["side"]): (i, v["observed"])
        for i, v in enumerate(historical["observations"])
    }
    events = {}
    profiles = {
        name: f"{SOURCES}/adapters/snapshot.json#/profiles/{label}"
        for label, profile in plan["profiles"].items()
        for name in profile["for"]
    }
    for name, item in sorted(items.items()):
        spec = item.spec
        repo = spec["repo"]
        sha = plan["targets"][repo]
        attempts = {"direct": _attempt("direct", item, design, later, sha)}
        if name in adapted:
            attempts["adapted"] = _attempt("adapted", adapted[name], design, later, sha)
        conditions = {
            case["id"]: _condition(name, i, case, ledger, attempts, extra)
            for i, case in enumerate(item.cases)
        }
        suffix = "py" if item.language == "python" else "mjs"
        probe = f"{SOURCES}/probes/{name}.{suffix}"
        require(Path(probe).is_file(), f"{name}: missing probe")
        events[name] = {
            "repo": repo,
            "title": spec["title"],
            "source": spec["source"],
            "before": revision(repo, spec["before"]),
            "after": revision(repo, spec["after"]),
            "later": revision(repo, sha),
            "scope": spec["scope"],
            "probe": probe,
            "snapshot_date": plan["date"],
            "adapter": profiles.get(name),
            "source_files": f"{HISTORY}/design.json#/incidents/{name}/files",
            "reproduced": scores["changes"][name]["reproduced"],
            "direct_files_equal_to_fix": name in later["summary"]["direct"]["unchanged"],
            "original_gap": plan["unported"].get(name),
            "context": _context(name, repo, sha),
            "conditions": conditions,
        }
    require(not extra, "supplement has unmatched inputs")
    revisions = {(e["repo"], e["after"]["commit"]) for e in events.values()}
    require(len(revisions) == len(events), "two change IDs share a repair commit")
    totals = summarize(events)
    require(totals["historical_records"] == len(ledger), "historical coverage changed")
    require(totals["historical_records"] == scores["totals"]["observations"], "duplicate observations")
    return events, totals, design, later


def _status(attempts):
    return (attempts.get("adapted") or attempts["direct"])["status"]


def _mode(event):
    modes = set()
    for condition in event["conditions"].values():
        attempts = condition["snapshot"]
        mode = "adapted" if "adapted" in attempts else "direct"
        modes.add("incomplete" if _status(attempts) == "incomplete" else mode)
    require(len(modes) == 1, "mixed snapshot coverage, inspect the inputs separately")
    return modes.pop()


def summarize(events):
    rows = [row for e in events.values() for row in e["conditions"].values()]
    observed = [row for row in rows if row["supplement"]]
    old = Counter(_status(r["snapshot"]) for r in rows)
    overlap = Counter(r["supplement"]["overlap"] for r in observed)
    later = Counter(_mode(e) for e in events.values())
    return {
        "projects": len({e["repo"] for e in events.values()}),
        "changes": len(events),
        "fault_inputs": sum(row["kind"] == "incident" for row in rows),
        "control_inputs": sum(row["kind"] == "control" for row in rows),
        "historical_records": sum(len(r["observations"]) for r in rows),
        "snapshot_changes": dict(later),
        "snapshot_inputs": dict(old),
        "supplement_changes": sum(
            any(r["supplement"] for r in e["conditions"].values()) for e in events.values()
        ),
        "supplement_inputs": len(observed),
        "supplement_overlap": dict(overlap),
        "inputs_with_later_evidence": len(rows) - old["incomplete"] + overlap["previously_incomplete"],
        "new_independent_changes_from_supplements": 0,
    }
