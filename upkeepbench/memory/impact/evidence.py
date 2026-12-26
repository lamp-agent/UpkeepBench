"""Source manifests and replayable file observations for two or more commits."""

from __future__ import annotations

from pathlib import Path

from ...incidents import runtime
from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from . import capture, fixtures, scoring

SCHEMA = "upkeepbench.memory.impact/1"
ROOT = Path("studies/memory-v0.12/impact")
RECEIPT = "05ca8fcd9e6caa4df12ac1a5824be4281c8bf398599345bbbc62fa7cbdfa1335"


def plan(panel):
    choices, _ = capture.profiles()
    return {
        "schema": SCHEMA,
        "repo": choices["original"].spec["repo"],
        "inputs": hash_value(panel),
        "limit": 2,
        "questions": 1,
        "schedules": list(scoring.SCHEDULES),
        "worker": runtime.worker_spec("python"),
        "profiles": {k: v.identity for k, v in choices.items()},
    }


def pack(runs, panel):
    """Share byte-identical observations, retaining a record for each worker."""
    revisions, reads = {}, {}
    for trial in runs:
        origin, observations = trial["origin"], trial["observations"]
        capture.verify_origin(origin)
        sha = origin["revision"]
        if sha in revisions or set(observations) != set(panel):
            raise ValueError("duplicate commit or missing workspaces")
        mapping = {}
        for key, row in observations.items():
            mapping[key] = {}
            for phase, view in row.items():
                digest = hash_value(view)
                mapping[key][phase] = digest
                reads[digest] = view
        revisions[sha] = {"origin": origin, "reads": mapping}
    return {"plan": plan(panel), "revisions": revisions, "views": reads}


def unpack(doc, panel):
    if (
        not isinstance(doc, dict)
        or set(doc) != {"plan", "revisions", "views"}
        or canonical(doc["plan"]) != canonical(plan(panel))
        or not isinstance(doc["views"], dict)
        or not isinstance(doc["revisions"], dict)
        or not doc["revisions"]
    ):
        raise ValueError("unexpected compaction experiment")
    views = doc["views"]
    if any(hash_value(v) != k for k, v in views.items()):
        raise ValueError("observation digest mismatch")
    seen, results = set(), {}
    for sha, entry in doc["revisions"].items():
        if not isinstance(entry, dict) or set(entry) != {"origin", "reads"}:
            raise ValueError("unexpected revision record")
        origin, mapping = entry["origin"], entry["reads"]
        capture.verify_origin(origin)
        if sha != origin["revision"] or not isinstance(mapping, dict) or set(mapping) != set(panel):
            raise ValueError("incomplete workspace inventory")
        observed = {}
        for key, row in mapping.items():
            if (
                not isinstance(row, dict)
                or set(row) != {"committed", "reopened"}
                or not all(isinstance(d, str) and d in views for d in row.values())
            ):
                raise ValueError("incomplete restart evidence")
            seen.update(row.values())
            observed[key] = {phase: views[d] for phase, d in row.items()}
        results[sha] = scoring.score(panel, observed)
    if seen != set(views):
        raise ValueError("unreferenced file evidence")
    return results


def comparison(doc, base, candidate):
    panel = fixtures.panel()
    results = unpack(doc, panel)
    if set(results) != {base, candidate}:
        raise ValueError("expected exactly the selected revisions")
    older, newer = results[base], results[candidate]
    return {
        "base": base,
        "candidate": candidate,
        "evidence_digest": hash_value(doc),
        "evidence": doc,
        "outcomes": results,
        "changes": scoring.contrast(panel, older, newer),
    }


def inspect(report):
    if not isinstance(report, dict) or not {"base", "candidate", "evidence"} <= set(report):
        raise ValueError("invalid comparison")
    actual = comparison(report["evidence"], report["base"], report["candidate"])
    if canonical(actual) != canonical(report):
        raise ValueError("comparison differs from the recorded files")
    return actual


def collect(checkout, revisions, workers):
    panel = fixtures.panel()
    inputs = [capture.select(checkout, sha) for sha in dict.fromkeys(revisions)]
    runs = [capture.measure(source, panel, workers) for source in inputs]
    return pack(runs, panel)


def fresh(checkout, doc, workers):
    actual = collect(checkout, doc["revisions"], workers)
    if canonical(actual) != canonical(doc):
        raise ValueError("rerun differs from archived files or source manifests")
    return sum(2 * len(v["reads"]) for v in doc["revisions"].values())


def published():
    doc = parse((ROOT / "observations.json").read_bytes())
    if hash_value(doc) != RECEIPT:
        raise ValueError("changed public file evidence")
    results = unpack(doc, fixtures.panel())
    return doc, results


def sample(*, reverse=False):
    doc, _ = published()
    incident = capture.profiles()[0]["original"].spec
    a, b = incident["before"], incident["after"]
    entries = {sha: doc["revisions"][sha] for sha in (a, b)}
    keys = {v for e in entries.values() for row in e["reads"].values() for v in row.values()}
    subset = {**doc, "revisions": entries, "views": {k: doc["views"][k] for k in keys}}
    return comparison(subset, b, a) if reverse else comparison(subset, a, b)
