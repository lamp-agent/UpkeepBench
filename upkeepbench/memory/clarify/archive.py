"""Collect and audit the follow-up without changing the earlier study."""

from __future__ import annotations

from ...incidents.study import save
from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from .. import design as parent
from .. import reference, storage
from ..study import _archived, _identity
from . import design, engine, policies, protocol, study

RECEIPT = "a37af9e2d5d279c6f38ac535ffe5f88c9afde6b205c0a6e76e9a3f02b1d390b6"
LABELS = (*policies.POLICIES, *parent.PILOTS)


def run(*, policy=None, actor=None, progress=None):
    """Collect actions on predicted files. Native verification can be performed afterwards."""
    plan = design.checked()
    if policy is not None and actor is None:
        who = {"type": "control", "name": policy}
        callback = study.scripted(policy)
    elif policy is None and actor is not None:
        who = actor.identity()
        _identity(who)
        if who["type"] == "control":
            raise ValueError("external controller cannot claim a control")
        callback = actor
    else:
        raise ValueError("choose one controller")
    store = reference.Simulator()
    panel = engine.prepare(store)
    _, records, result = study.evaluate(store, panel, actor=callback, progress=progress)
    if design.checked() != plan or (actor is not None and actor.identity() != who):
        raise ValueError("changed protocol or controller")
    return {
        "protocol": plan,
        "identity": who,
        "mode": "simulated",
        "records": records,
        "results": result,
        "file_observations": hash_value(storage.pack(store.views)),
        "transitions": reference.verify(store),
    }


def _replay(identity, records, store, panel):
    if not isinstance(identity, dict) or not isinstance(records, dict):
        raise ValueError("missing recorded calls")
    if identity.get("type") == "control":
        if set(identity) != {"type", "name"} or identity["name"] not in policies.POLICIES:
            raise ValueError("unknown calibration control")
        details = study.evaluate(store, panel, actor=study.scripted(identity["name"]))
        if canonical(records) != canonical(details[1]):
            raise ValueError("control replies changed")
        return details
    _identity(identity)
    return study.evaluate(store, panel, recording=records)


def inspect(report):
    if (
        not isinstance(report, dict)
        or set(report)
        != {"protocol", "mode", "identity", "records", "results", "file_observations", "transitions"}
        or report["mode"] != "simulated"
        or report["protocol"] != design.checked()
    ):
        raise ValueError("unexpected calibration run")
    store = reference.Simulator()
    panel = engine.prepare(store)
    who = report["identity"]
    traces, records, result = _replay(who, report["records"], store, panel)
    if (
        canonical(report["results"]) != canonical(result)
        or type(report["transitions"]) is not int
        or reference.verify(store) != report["transitions"]
        or hash_value(storage.pack(store.views)) != report["file_observations"]
    ):
        raise ValueError("run does not agree with its decisions")
    label = who.get("name", who["type"])
    return {
        "mode": "simulated",
        "panel": panel,
        "traces": {label: traces},
        "identities": {label: who},
        "results": {label: result},
        "records": {label: records},
    }, store


def _panel(store, pilots):
    plan = design.checked()
    panel = engine.prepare(store)
    details = {
        "mode": "recorded",
        "panel": panel,
        "traces": {},
        "identities": {},
        "results": {},
        "records": {},
    }
    if set(pilots) != set(parent.PILOTS):
        raise ValueError("missing or unexpected pilot")
    for label in LABELS:
        if label in policies.POLICIES:
            who = {"type": "control", "name": label}
            traces, records, result = study.evaluate(store, panel, actor=study.scripted(label))
        else:
            pilot = pilots[label]
            if (
                not isinstance(pilot, dict)
                or set(pilot) != {"identity", "records", "protocol"}
                or pilot["protocol"] != plan
            ):
                raise ValueError("unexpected pilot document")
            who = pilot["identity"]
            _identity(who)
            if who["type"] != "local" or who["weights_sha256"] != parent.PILOTS[label]["weights_sha256"]:
                raise ValueError("unexpected model data")
            traces, records, result = _replay(who, pilot["records"], store, panel)
        details["identities"][label] = who
        details["traces"][label] = traces
        details["records"][label] = records
        details["results"][label] = result
    reference.verify(store)
    return details


def _results(details, data):
    return {
        "protocol": design.checked(),
        "panel": study.shared(details["panel"]),
        "transitions": len(data["transitions"]),
        "storage_digest": hash_value(data),
        "identities": details["identities"],
        "call_digests": {k: hash_value(v) for k, v in details["records"].items()},
        "results": details["results"],
    }


def publish(store, reports, root=protocol.ROOT):
    """Bind simulator-collected pilot actions to the actual files produced by native workers."""
    if (
        not isinstance(store, storage.Store)
        or isinstance(store, reference.Simulator)
        or store.sources is None
    ):
        raise ValueError("publishing requires the native component")
    if set(reports) != set(parent.PILOTS):
        raise ValueError("need both pilots")
    pilots = {}
    for label, report in reports.items():
        inspect(report)
        pilots[label] = {key: report[key] for key in ("identity", "protocol", "records")}
    details = _panel(store, pilots)
    for label, report in reports.items():
        if canonical(details["results"][label]) != canonical(report["results"]):
            raise ValueError("real file replay changed a pilot result")
    data = storage.pack(store.views)
    results = _results(details, data)
    for label, value in pilots.items():
        save(root / (label + ".json"), value)
    save(root / "storage.json", data)
    save(root / "results.json", results)
    return hash_value(results)


def review(root=protocol.ROOT):
    if design.checked(root) != design.checked():
        raise ValueError("different design")
    pilots = {k: parse((root / (k + ".json")).read_bytes()) for k in parent.PILOTS}
    data = parse((root / "storage.json").read_bytes())
    store = _archived(data)
    details = _panel(store, pilots)
    result = _results(details, data)
    if hash_value(result) != RECEIPT or canonical(result) != canonical(
        parse((root / "results.json").read_bytes())
    ):
        raise ValueError("different calibration receipt")
    return details, store


def read(path=None):
    return review() if path is None else inspect(parse(path.read_bytes()))
