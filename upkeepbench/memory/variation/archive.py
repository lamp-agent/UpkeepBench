"""Recreate each run from calls, verify file operations and keep the studies separate."""

from __future__ import annotations

from ...incidents.study import save
from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from .. import reference, storage
from ..clarify import archive as earlier
from ..design import PILOTS
from ..study import _archived, _identity
from . import cross, ledger, pairs, trial

RECEIPT = "dcc261c99e32d6bbad99df5ebebf896b2571a6570cbf617a05180c3d25a77712"
SPEAKER_RECEIPT = "397428d1c314d9ea452ab02afe3b11149b30eb2d11d5f575cf440c5ac382dc31"


def _prepare(store, experiment):
    if experiment is trial:
        return pairs.prepare(store)
    if experiment is cross:
        return cross.prepare(store)
    raise ValueError("unknown wording comparison")


def _evaluate(experiment, store, panels, who, **kwargs):
    if experiment is cross:
        traces, records = cross.evaluate(store, panels, **kwargs)
        out = cross.summary(panels, traces, records)
    else:
        traces, records, counts = trial.evaluate(store, panels, **kwargs)
        out = {
            "responses": hash_value(records),
            "scores": counts,
            "wording": trial.contrast(traces["original"], traces["retold"]),
        }
    return traces, records, {"identity": who, **out}


def run(*, policy=None, actor=None, progress=None, experiment=trial):
    plan = experiment.checked()
    if policy is not None and actor is None:
        who = {"type": "control", "name": policy}
        callback = pairs.actor(policy)
    elif policy is None and actor is not None:
        who = actor.identity()
        _identity(who)
        if who["type"] == "control":
            raise ValueError("external controller cannot claim a control")
        callback = actor
    else:
        raise ValueError("choose one controller")
    store = reference.Simulator()
    panels = _prepare(store, experiment)
    _, records, result = _evaluate(experiment, store, panels, who, actor=callback, progress=progress)
    if experiment.checked() != plan or (actor is not None and actor.identity() != who):
        raise ValueError("protocol or controller changed")
    return {
        "protocol": plan,
        "mode": "simulated",
        "records": records,
        "results": result,
        "transitions": reference.verify(store),
        "storage_digest": hash_value(storage.pack(store.views)),
    }


def inspect(doc, experiment=trial):
    if not isinstance(doc, dict) or set(doc) != {
        "protocol",
        "mode",
        "records",
        "results",
        "transitions",
        "storage_digest",
    }:
        raise ValueError("unexpected paired run")
    if doc["protocol"] != experiment.checked() or doc["mode"] != "simulated":
        raise ValueError("different wording plan or storage mode")
    if not isinstance(doc["results"], dict) or not isinstance(doc["results"].get("identity"), dict):
        raise ValueError("missing controller identity")
    who = doc["results"]["identity"]
    store = reference.Simulator()
    panels = _prepare(store, experiment)
    if who.get("type") == "control":
        if set(who) != {"type", "name"}:
            raise ValueError("invalid policy")
        label = who["name"]
        traces, records, out = _evaluate(experiment, store, panels, who, actor=pairs.actor(label))
        if canonical(doc["records"]) != canonical(records):
            raise ValueError("policy decisions changed")
    else:
        _identity(who)
        label = who["type"]
        traces, _, out = _evaluate(experiment, store, panels, who, recording=doc["records"])
    if (
        canonical(doc["results"]) != canonical(out)
        or type(doc["transitions"]) is not int
        or doc["transitions"] != reference.verify(store)
        or doc["storage_digest"] != hash_value(storage.pack(store.views))
    ):
        raise ValueError("results do not match the saved calls")
    return {label: out}, {label: traces}, store


def _panel(store, pilots, experiment=trial):
    if set(pilots) != set(PILOTS):
        raise ValueError("need both paired pilots")
    plan = experiment.checked()
    panels = _prepare(store, experiment)
    prior, _ = earlier.review()
    report, traces_by_name = {}, {}
    controls = cross.CONTROLS if experiment is cross else pairs.POLICIES
    for label in (*controls, *PILOTS):
        if label in controls:
            who = {"type": "control", "name": label}
            data = _evaluate(experiment, store, panels, who, actor=pairs.actor(label))
        else:
            pilot = pilots[label]
            if set(pilot) != {"protocol", "identity", "records"} or pilot["protocol"] != plan:
                raise ValueError("wrong paired sample")
            who = pilot["identity"]
            _identity(who)
            if who != prior["identities"][label]:
                raise ValueError("model differs from the earlier sample")
            data = _evaluate(experiment, store, panels, who, recording=pilot["records"])
        traces, _, out = data
        if label in PILOTS and experiment is trial:
            out["repeat"] = trial.contrast(prior["traces"][label], traces["original"])
        report[label] = out
        traces_by_name[label] = traces
    return {
        "protocol": plan,
        "results": report,
        "transitions": reference.verify(store),
        "storage_digest": hash_value(storage.pack(store.views)),
    }, traces_by_name


def _parent(experiment):
    return ledger.paired() if experiment is cross else ledger.base()


def publish(store, pilots, experiment=trial):
    if (
        not isinstance(store, storage.Store)
        or isinstance(store, reference.Simulator)
        or store.sources is None
    ):
        raise ValueError("publishing requires native storage observations")
    doc, _ = _panel(store, pilots, experiment)
    parent = _parent(experiment)
    delta = ledger.pack(store.views, parent)
    if hash_value(ledger.restore(delta, parent)) != doc["storage_digest"]:
        raise ValueError("incomplete paired file evidence")
    for name, pilot in pilots.items():
        save(experiment.ROOT / (name + ".json"), pilot)
    save(experiment.ROOT / "storage.json", delta)
    save(experiment.ROOT / "results.json", doc)
    return hash_value(doc)


def review(experiment=trial):
    root = experiment.ROOT
    pilots = {k: parse((root / (k + ".json")).read_bytes()) for k in PILOTS}
    store = _archived(ledger.restore(parse((root / "storage.json").read_bytes()), _parent(experiment)))
    result, traces = _panel(store, pilots, experiment)
    receipt = SPEAKER_RECEIPT if experiment is cross else RECEIPT
    if hash_value(result) != receipt or canonical(result) != canonical(
        parse((root / "results.json").read_bytes())
    ):
        raise ValueError("different wording study results")
    return result["results"], traces, store
