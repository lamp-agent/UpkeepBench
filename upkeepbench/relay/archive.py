"""Reconstruct the study from transcripts. Replay prior outcomes or run each distinct job again."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..watch.study import read
from . import catalog, engine, preflight, study, transfer
from .runtime import Runtime
from .study import ROOT

# Preserve the prospective design. The public preview reports acquired data only.
CANDIDATES = ("granite", "pilot")
UNAVAILABLE = {"large": "Not acquired in this preview. Insufficient idle device and host memory."}

NAMES = ("preflight", *engine.POLICIES, *CANDIDATES)
MEMBERS = ("design", "ledger", "results", *CANDIDATES)


def _diagnostics(result):
    """Separate malformed letters from transaction failures and repeated visible orders."""
    own = [r for r in result["rows"] if r["arm"] == "own"]
    kept = [r for r in own if result["log"][f"{r['id']}-{r['bit']}-own"][1]["valid"]]
    ids = {(r["id"], r["bit"]) for r in kept}
    filtered = {
        arm: sum(
            row["strict"] for row in result["rows"] if row["arm"] == arm and (row["id"], row["bit"]) in ids
        )
        for arm in ("own", "erased")
    }
    repeats = {}
    for d in ("30", "75"):
        repeats[d] = {}
        for arm in ("own", "erased"):
            days = [
                s["days"][d] for row in result["rows"] if row["arm"] == arm for s in row["services"].values()
            ]
            lost = sum(
                any(i == 0 for i, _ in s["days"][d]["failed"].get(catalog.module(n).PAIR[0], []))
                for row in result["rows"]
                if row["arm"] == arm
                for n, s in row["services"].items()
            )
            repeats[d][arm] = dict(
                classic_total=len(days),
                classic_passed=len(days) - lost,
                unseen_order_jobs=sum(t["owner_hidden_jobs"] - 1 for t in days),
                unseen_order_passed=sum(t["owner_hidden_passed"] for t in days) - len(days) + lost,
            )
    return dict(valid_handoffs=len(kept), strict_given_valid=filtered, owner_orders=repeats)


def _summary(results, audit, raw, entries):
    apps = {}
    for name in catalog.NAMES:
        m = catalog.module(name)
        apps[name] = dict(
            title=m.TITLE,
            task=m.TASK,
            change=m.CHANGE,
            versions=list(m.PAIR),
            sources=list(m.SOURCES),
            original=m.ORIGINAL,
        )
    for label, result in results.items():
        result["diagnostics"] = _diagnostics(result)
        if label in raw:
            rows = raw[label]["rows"]
            result.update(calls=len(rows), usage=engine.usage(rows) if label != "pilot" else None)
    for name in engine.POLICIES:
        scores = results[name]["summary"]
        expected = (8, 4) if name == "reference" else (0, 0)
        if (scores["own"]["strict"], scores["erased"]["strict"]) != expected:
            raise ValueError("control behavior changed for " + name)
    return dict(
        applications=apps,
        worklists={p.id: list(p.names) for p in catalog.pairs()},
        models=results,
        unavailable=UNAVAILABLE,
        preflight=audit,
        unique=dict(batches=len(entries), jobs=sum(item["source"]["count"] for item in entries)),
    )


def _run(name, runtime, raw, spec):
    if name == "preflight":
        return dict(primary=preflight.audit(runtime), transfer=transfer.audit(runtime))
    if name in engine.POLICIES:
        results = engine.evaluate(runtime, None, policy=name)[1]
    else:
        results = study.replay(name, raw[name], runtime, spec)
    results["transfer"] = transfer.measure(name, raw, runtime)
    return results


def _ledger(groups):
    entries, routes, keys = [], {}, {}
    for name in NAMES:
        order = []
        for record in groups[name]:
            key = hash_value(record["source"])
            if key not in keys:
                keys[key] = len(entries)
                entries.append(record)
            i = keys[key]
            if canonical(entries[i]) != canonical(record):
                raise ValueError("incompatible worker outcomes")
            order.append(i)
        routes[name] = order
    return dict(entries=entries, routes=routes)


def rebuild(spec, raw, ledger, *, live=None):
    results, groups = {}, {}
    for name in NAMES:
        route = ledger["routes"][name]
        if any(type(i) is not int or i < 0 or i >= len(ledger["entries"]) for i in route):
            raise ValueError("invalid ledger index")
        rows = [ledger["entries"][i] for i in route]
        runtime = Runtime(records=rows) if live is None else live()
        results[name] = _run(name, runtime, raw, spec)
        groups[name] = runtime.export()
    if canonical(_ledger(groups)) != canonical(ledger):
        raise ValueError("unused, altered or inconsistent worker results")
    audit = results.pop("preflight")
    return _summary(results, audit, raw, ledger["entries"])


def _index(data):
    return {name: hash_value(data[name]) for name in MEMBERS}


def _write(dest, data):
    with dest.open("x", encoding="utf8", newline="\n") as fp:
        fp.write(canonical(data) + "\n")


def assemble(folder: Path):
    """Build once from local acquisition artifacts. No access to the worker cache required."""
    spec = study.frozen()
    raw = {k: read(folder / (k + ".json")) for k in CANDIDATES}
    groups = {}
    for name in NAMES:
        groups[name] = read(folder / (name + ".complete.json"))["ledger"]
    ledger = _ledger(groups)
    results = rebuild(spec, raw, ledger)
    data = dict(design=spec, ledger=ledger, results=results, **raw)
    for key in (*CANDIDATES, "ledger", "results"):
        _write(ROOT / (key + ".json"), data[key])
    _write(ROOT / "index.json", _index(data))
    return results


def check(*, rerun=False, cache=Path("runs/wheels"), workers=3):
    if set(CANDIDATES) | set(UNAVAILABLE) != set(study.CANDIDATES) or set(CANDIDATES) & set(UNAVAILABLE):
        raise ValueError("planned candidates not accounted for")
    data = {k: read(ROOT / (k + ".json")) for k in MEMBERS}
    if canonical(_index(data)) != canonical(read(ROOT / "index.json")):
        raise ValueError("Relay artifact mismatch")
    spec = study.frozen()
    raw = {k: data[k] for k in CANDIDATES}
    result = rebuild(spec, raw, data["ledger"])
    if canonical(result) != canonical(data["results"]):
        raise ValueError("Relay summaries or trajectories changed")
    if rerun:
        # Start empty every time. Share executions with identical inputs within this invocation only.
        with TemporaryDirectory() as tmp:

            def live():
                return Runtime(cache, workers=workers, resume=Path(tmp))

            actual = rebuild(spec, raw, data["ledger"], live=live)
        if canonical(actual) != canonical(result):
            raise ValueError("fresh Docker results disagree")
    return result
