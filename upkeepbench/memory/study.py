"""Package scored sessions and replay the complete development study without a model."""

from __future__ import annotations

import re

from ..incidents.study import save
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from . import controllers, design, protocol, reference, runner, storage

RECEIPT = "3a1cbfbc0204d7ce9dff75ca1c20eb645f9253340042c3227ceb9dcb04f6c8f9"


def select(service=None):
    rows = protocol.cases()
    if service is None:
        return rows
    result = [c for c in rows if c["id"].removesuffix("-reverse") == service]
    if len(result) != 2:
        raise ValueError("select a complete service and its opposite starting value")
    return result


def _identity(meta):
    if not isinstance(meta, dict):
        raise ValueError("expected a controller identity")
    kind = meta.get("type")
    if kind == "control":
        if set(meta) != {"type", "name"} or meta["name"] not in controllers.POLICIES:
            raise ValueError("unknown scripted controller")
        return
    if kind == "client" and set(meta) == {"type", "python_sha256"}:
        digest = meta["python_sha256"]
    elif (
        kind == "local"
        and set(meta) == {"type", "server", "weights_sha256", "context", "slots"}
        and type(meta["slots"]) is int
        and type(meta["context"]) is int
        and (meta["slots"], meta["context"]) == (1, 8192)
        and isinstance(meta["server"], str)
        and meta["server"]
    ):
        digest = meta["weights_sha256"]
    else:
        raise ValueError("unknown controller identity")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("bad controller digest")


def run(rows, store, *, policy=None, actor=None, workers=1, progress=None):
    plan = design.checked()
    if policy is not None and actor is None:
        identity = {"type": "control", "name": policy}
        callback = controllers.scripted(policy)
    elif policy is None and actor is not None:
        identity = actor.identity()
        callback = actor
        if workers != 1:
            raise ValueError("external controllers must run one request at a time")
    else:
        raise ValueError("choose one controller")
    _identity(identity)
    _, records, totals = runner.run(rows, store, actor=callback, workers=workers, progress=progress)
    if design.checked() != plan or (actor is not None and actor.identity() != identity):
        raise ValueError("controller or protocol changed during collection")
    reference.verify(store)
    return {
        "protocol": plan,
        "identity": identity,
        "storage_mode": "simulated" if isinstance(store, reference.Simulator) else "recorded",
        "services": [r["id"] for r in rows],
        "records": records,
        "results": totals,
        "storage": storage.pack(store.views),
    }


def _replay(rows, store, identity, recording):
    _identity(identity)
    if identity["type"] == "control":
        traces, expected, score = runner.control(identity["name"], rows, store)
        if recording is not None and canonical(expected) != canonical(recording):
            raise ValueError("control responses changed")
        return traces, expected, score
    if recording is None:
        raise ValueError("missing controller decisions")
    return runner.run(rows, store, recording=recording)


def _archived(archive):
    # Store(archive=None) runs the real component. Offline review must never enter that mode.
    if not isinstance(archive, dict):
        raise ValueError("missing native storage archive")
    try:
        return storage.Store(archive=archive)
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError("malformed native storage archive") from exc


def _verified_run(report):
    if not isinstance(report, dict) or set(report) != {
        "protocol",
        "identity",
        "storage_mode",
        "services",
        "records",
        "results",
        "storage",
    }:
        raise ValueError("incorrect run format")
    if report["storage_mode"] not in ("recorded", "simulated"):
        raise ValueError("unknown storage mode")
    if report["protocol"] != design.checked() or not isinstance(report["records"], dict):
        raise ValueError("wrong protocol or absent decisions")
    names = report["services"]
    if not isinstance(names, list) or not names or not isinstance(names[0], str):
        raise ValueError("no services selected")
    rows = select(names[0]) if len(names) == 2 else select()
    if names != [c["id"] for c in rows]:
        raise ValueError("incomplete service selection")
    store = _archived(report["storage"])
    traces, records, summary = _replay(rows, store, report["identity"], report["records"])
    reference.verify(store)
    if canonical(summary) != canonical(report["results"]):
        raise ValueError("score disagrees with the archived decisions")
    return summary, store, traces, records


def inspect(report):
    summary, store, _, _ = _verified_run(report)
    return summary, store


def review_run(path):
    report = parse(path.read_bytes())
    result, _, traces, records = _verified_run(report)
    meta = report["identity"]
    label = meta.get("name", meta["type"])
    return {
        "storage_mode": report["storage_mode"],
        "results": {label: result},
        "traces": {label: traces},
        "records": {label: records},
        "identities": {label: meta},
    }


def _evaluate(root, store, recordings):
    plan = design.checked(root)
    rows = select()
    results, logs, traces, identities = {}, {}, {}, {}
    for label in (*controllers.POLICIES, *design.PILOTS):
        if label in controllers.POLICIES:
            meta = {"type": "control", "name": label}
            recording = None
        else:
            source = recordings[label]
            if (
                not isinstance(source, dict)
                or set(source) != {"protocol", "identity", "records"}
                or source["protocol"] != plan
            ):
                raise ValueError("missing pilot or mismatched protocol")
            meta = source["identity"]
            _identity(meta)
            if (
                meta["type"] != "local"
                or meta["weights_sha256"] != design.PILOTS[label]["weights_sha256"]
            ):
                raise ValueError("pilot identity mismatch")
            recording = source["records"]
        identities[label] = meta
        traces[label], logs[label], results[label] = _replay(rows, store, meta, recording)
    return {
        "traces": traces,
        "records": logs,
        "results": results,
        "identities": identities,
        "storage_mode": "recorded",
    }


def summary(root, details, archive):
    return {
        "protocol": design.checked(root),
        "identities": details["identities"],
        "storage": hash_value(archive),
        "transitions": len(archive["transitions"]),
        "recordings": {k: hash_value(v) for k, v in details["records"].items()},
        "results": details["results"],
    }


def _verified(root):
    recordings = {k: parse((root / (k + ".json")).read_bytes()) for k in design.PILOTS}
    archive = parse((root / "storage.json").read_bytes())
    store = _archived(archive)
    details = _evaluate(root, store, recordings)
    reference.verify(store)
    actual = summary(root, details, archive)
    if canonical(actual) != canonical(parse((root / "results.json").read_bytes())):
        raise ValueError("stored scores or evidence differ")
    if hash_value(actual) != RECEIPT:
        raise ValueError("published memory archive changed")
    return details, store


def review(root=protocol.ROOT):
    return _verified(root)[0]


def rerun(source_cache, workers, root=protocol.ROOT):
    _, store = _verified(root)
    return store.rerun(source_cache, workers)


def assemble(root, store, recordings):
    """Build an archive in a new study directory containing the frozen design."""
    if set(recordings) != set(design.PILOTS):
        raise ValueError("missing planned pilots")
    if isinstance(store, reference.Simulator):
        raise ValueError("the public study requires recorded native storage")
    details = _evaluate(root, store, recordings)
    reference.verify(store)
    archive = storage.pack(store.views)
    results = summary(root, details, archive)
    for label, value in recordings.items():
        save(root / (label + ".json"), value)
    save(root / "storage.json", archive)
    save(root / "results.json", results)
    return hash_value(results)
