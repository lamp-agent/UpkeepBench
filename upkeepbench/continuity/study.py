"""Offline checks for the receipt study. Candidate scripts are never imported here."""
from __future__ import annotations

from hashlib import sha256

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..watch.study import read
from . import catalog, client, collect, diagnostics, handoff, pilot, protocol, schedule, score, shortcuts

DATA = ("design", "executions", "large", "granite", "receipt", "pilot-design", "pilot", "results", "diagnostics")


def integrity(path):
    return {name + ".json": sha256((path / (name + ".json")).read_bytes()).hexdigest()
            for name in DATA}


def summarize_calls(rows):
    usage = [r["record"]["usage"] for r in rows]
    return dict(calls=len(usage), **{field: sum(r[field] for r in usage)
                                    for field in ("prompt_tokens", "completion_tokens", "elapsed_ms")})


def evaluate(path, *, studies=None, ledger=None):
    studies = studies or path.parent
    spec = read(path / "design.json")
    if canonical(spec) != canonical(collect.design(studies)):
        raise ValueError("protocol drift")
    if canonical(pilot.design()) != canonical(read(path / "pilot-design.json")):
        raise ValueError("pilot scope changed")
    evidence = read(path / "executions.json") if ledger is None else ledger
    table = catalog.verify(evidence)
    models = {}
    usage = {}
    for label in spec["models"]:
        raw = read(path / (label + ".json"))
        records = collect.verify(raw, label, spec)
        models[label] = score.score(records, table)
        usage[label] = summarize_calls(raw["rows"])
    models["receipt"] = score.score(client.verify(read(path / "receipt.json")), table)
    details = pilot.score(read(path / "pilot.json"), table)
    return dict(version=protocol.VERSION, models=models, usage=usage, pilot=details,
                audit=dict(installations=len(table), executions=sum(map(len, table.values())),
                           batches=len(evidence), digest=hash_value(evidence)),
                schedule=schedule.evaluate(studies), ceilings=shortcuts.evaluate())


def check(path):
    if integrity(path) != read(path / "sha256.json"):
        raise ValueError("study files differ from checksums")
    expected = read(path / "results.json")
    actual = evaluate(path)
    if canonical(expected) != canonical(actual):
        raise ValueError("scores disagree with observations or decisions")
    if canonical(diagnostics.evaluate(path, actual)) != canonical(read(path / "diagnostics.json")):
        raise ValueError("component diagnostics changed")
    return actual


def followup_integrity(path):
    return {name + ".json": sha256((path / "handoff" / (name + ".json")).read_bytes()).hexdigest()
            for name in ("design", "large", "granite", "results")}


def check_followup(path, ledger=None):
    root = path / "handoff"
    if followup_integrity(path) != read(root / "sha256.json"):
        raise ValueError("follow-up files differ from checksums")
    table = catalog.verify(ledger) if ledger is not None else None
    actual = handoff.evaluate(path, table)
    if canonical(actual) != canonical(read(root / "results.json")):
        raise ValueError("cannot reproduce typed handoff")
    return actual
