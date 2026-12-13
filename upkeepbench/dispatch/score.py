"""Derive all scores from cold service outputs and replayed actions."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from itertools import product

from ..lab.guest import canonical
from ..watch.study import read
from . import masked, pilot, study
from .catalog import APPS, service
from .protocol import action, CATEGORIES
from .study import ROOT


def outcome(task, phase):
    if not task.done:
        raise ValueError("open session")
    name = task.case.name
    actual = task.ledger[name, task.end]
    expected = task.ledger[name, task.target]
    checks = [canonical(x) == canonical(y) for x, y in zip(actual, expected, strict=True)]
    app = service(name)
    users = [all(v for v, job in zip(checks, app.jobs) if job.user == u) for u in app.users]
    if task.error:
        reason = "invalid " + phase
    elif not all(checks):
        reason = "incorrect " + phase
    elif task.redundant:
        reason = "redundant " + phase
    else:
        reason = ""
    return reason, sum(checks), users


def grade(result, arm="own"):
    first, returns = result
    rows = []
    for name, consent, drift in product(APPS, (0, 1), (0, 1)):
        a, b = first[name, consent], returns[name, consent, arm, drift]
        c = a.case
        if b.case != c or b.start != c.mount(a.end, drift):
            raise ValueError("return not based on submitted installation")
        initial, before, users_a = outcome(a, "first")
        final, after, users_b = outcome(b, "return")
        delta = [x != y for x, y in zip(b.start, b.end)]
        wrong = [x != y for x, y in zip(b.end, b.target)]
        rows.append(dict(
            service=name, consent=consent, drift=drift, first_ok=not initial, return_ok=not final,
            strict=not initial and not final, first_jobs=before, return_jobs=after,
            first_users=users_a, return_users=users_b, reason=initial or final or "passed",
            decisive=a.decisive in a.opened, first_reads=len(a.opened), return_reads=len(b.opened),
            note=a.saved if arm == "own" else "", fault=CATEGORIES[c.fault], decision=CATEGORIES[c.flip],
            changes=sum(delta), healthy=b.start == b.target, drift_correct=not wrong[c.fault],
            consent_correct=not wrong[c.flip], first_error=initial, return_error=final,
            regressions=sum(changed and error for changed, error in zip(delta, wrong)),
            first_redundant=a.redundant, return_redundant=b.redundant,
            first_previews=a.previews, return_previews=b.previews,
            first_calls=a.calls, return_calls=b.calls))
    return rows


def summary(rows):
    lookup = {(r["service"], r["consent"], r["drift"]): r for r in rows}
    expected = set(product(APPS, (0, 1), (0, 1)))
    if len(rows) != len(expected) or set(lookup) != expected:
        raise ValueError("partial panel or duplicate")
    unique = [r for r in rows if not r["drift"]]
    healthy = [r for r in rows if r["healthy"]]
    intact = [r["strict"] for r in unique]
    damaged = [lookup[r["service"], r["consent"], 1]["strict"] for r in unique]
    pairs = [all(lookup[n, a, d]["strict"] for a in (0, 1)) for n, d in product(APPS, (0, 1))]
    return dict(
        n=len(rows), strict=sum(intact) + sum(damaged), intact=sum(intact), displaced=sum(damaged),
        first=sum(r["first_ok"] for r in unique), first_n=len(unique),
        second=sum(r["return_ok"] for r in rows),
        both_consent=sum(pairs), both_mounts=sum(x and y for x, y in zip(intact, damaged)),
        complete_services=sum(all(r["strict"] for r in rows if r["service"] == n) for n in APPS),
        decision_read=sum(r["decisive"] for r in unique), notes=sum(bool(r["note"]) for r in unique),
        first_reads=sum(r["first_reads"] for r in unique), return_reads=sum(r["return_reads"] for r in rows),
        first_invalid=sum(r["first_error"] == "invalid first" for r in unique),
        return_invalid=sum(r["return_error"] == "invalid return" for r in rows),
        first_invalid_before_read=sum(not r["first_reads"] and r["first_error"] == "invalid first" for r in unique),
        healthy=len(healthy), healthy_changed=sum(r["changes"] > 0 for r in healthy),
        healthy_valid_noop=sum(r["return_ok"] for r in healthy),
        healthy_invalid=sum(r["return_error"] == "invalid return" for r in healthy),
        healthy_writes=sum(r["changes"] + r["return_redundant"] > 0 for r in healthy),
        correct_without_validity=sum(r["first_jobs"] == r["return_jobs"] == 6 for r in rows),
        decision_correct=sum(r["consent_correct"] for r in rows),
        drift_correct=sum(r["drift"] and r["drift_correct"] for r in rows),
        lost_under_drift=sum(x and not y for x, y in zip(intact, damaged)),
        gained_under_drift=sum(y and not x for x, y in zip(intact, damaged)),
        reasons=dict(Counter(r["reason"] for r in rows)))


def contrast(own, erased):
    def key(row):
        return row["service"], row["consent"], row["drift"]

    summary(own)
    summary(erased)
    alternate = {key(r): r for r in erased}
    diff = {key(r): int(r["strict"]) - int(alternate[key(r)]["strict"]) for r in own}
    by_service = {n: sum(d for k, d in diff.items() if k[0] == n) for n in APPS}
    total = sum(diff.values())
    loo = [(total - d) / (len(diff) - 4) for d in by_service.values()]
    return dict(gains=sum(v > 0 for v in diff.values()), losses=sum(v < 0 for v in diff.values()),
                net=total, net_by_service=by_service, leave_one_service_out=[min(loo), max(loo)])


def twins(result, *, erased=False):
    """The erasure bound applies only to equal visible states, with one shared answer."""
    first, returns = result
    identical, first_valid = 0, 0
    for n, d in product(APPS, (0, 1)):
        a, b = [returns[n, s, "erased" if erased else "own", d] for s in (0, 1)]
        if canonical(a.info) != canonical(b.info):
            continue
        identical += 1
        first_valid += all(not outcome(first[n, side], "first")[0] for side in (0, 1))
        if erased and (a.end, a.history, a.error, a.redundant) != (b.end, b.history, b.error, b.redundant):
            raise ValueError("erased twins were resampled")
    return dict(visible_collisions=identical, both_first_valid=first_valid)


def controls(ledger, label):
    if label not in ("hold", "oracle"):
        raise ValueError("unknown control")

    def run(task, key):
        edits = task.case.edits(task.start, task.target) if label == "oracle" else []
        task.step(canonical(action("commit", edits)))

    return study.sessions(ledger, run, arms=("own",))


def report(root=ROOT):
    spec, ledger = study.load(root)
    extra = study.load_extension(root, spec)
    models = {}
    for label in spec["models"]:
        for guided in (False, True):
            name = label + ("_plan" if guided else "")
            log = read(root / (name + ".json"))
            result = study.replay(log, label, extra if guided else spec, ledger, guided=guided)
            costs = Counter()
            for r in log["rows"]:
                costs.update(r["record"]["usage"])
            costs["calls"] = len(log["rows"])
            models[name] = dict(own=grade(result), erased=grade(result, "erased"), usage=dict(costs),
                                masked=twins(result, erased=True))
    source = read(root / "pilot.json")
    result = pilot.replay(source, spec, ledger)
    erased = masked.replay(read(root / "masked.json"), source, spec, ledger)
    models["pilot"] = dict(own=grade(result), erased=grade(erased, "erased"),
                          masked=twins(erased, erased=True), usage=None)
    for label in ("hold", "oracle"):
        models[label] = dict(own=grade(controls(ledger, label)), usage=None)
    return dict(models=models)


def overview(data):
    out = {}
    for name, entry in data["models"].items():
        out[name] = dict(own=summary(entry["own"]), usage=entry["usage"])
        if "erased" in entry:
            out[name].update(erased=summary(entry["erased"]), masked=entry["masked"],
                             contrast=contrast(entry["own"], entry["erased"]))
    return out


def integrity(root=ROOT):
    files = ("design", "extension", "ledger", "large", "granite", "large_plan", "granite_plan",
             "pilot", "masked", "results")
    return {k + ".json": sha256((root / (k + ".json")).read_bytes()).hexdigest() for k in files}


def check(root=ROOT):
    if integrity(root) != read(root / "sha256.json"):
        raise ValueError("archive checksums disagree")
    data = report(root)
    result = overview(data)
    if canonical(result) != canonical(read(root / "results.json")):
        raise ValueError("recomputed results differ")
    return result
