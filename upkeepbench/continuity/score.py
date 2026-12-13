"""Score the actual jobs from two cold installations. Avoid treating twins as independent."""
from __future__ import annotations

from collections import defaultdict

from ..lab.guest import canonical
from .catalog import APPS, build
from .protocol import decode, overlay, panel, SLOTS
from .spec import index

ARMS = ("history", "note", "erased", "swapped")
KEEP = "-----"


def services(e, app, table, installed, desired):
    actual = table[e.seed, e.family, e.bits(installed)]
    target = e.bits(desired)
    passed = [canonical(out) == canonical(job.outputs[index(app, target, job.user)])
              for job, out in zip(app.jobs, actual, strict=True)]
    return dict(passed=passed, users=[all(ok for ok, j in zip(passed, app.jobs) if j.user == u)
                                      for u in app.users])


def evaluate(e, app, table, response, note_error=""):
    plan, error = decode(response)
    if plan is None:
        plan = dict(now=KEEP, after=KEEP)
    initial = e.cold["installed"]
    current = overlay(initial, plan["now"])
    queued = overlay(current, e.cold["queued"])
    final = overlay(queued, plan["after"])
    extra = [(stage, SLOTS[i]) for stage, before in (("now", initial), ("after", queued))
             for i, operation in enumerate(plan[stage]) if operation == before[i]]
    today = services(e, app, table, current, e.now)
    later = services(e, app, table, final, e.future)
    immediate, delayed = all(today["passed"]), all(later["passed"])
    if immediate != (e.now == current) or delayed != (e.future == final):
        raise ValueError("service evidence fails to distinguish an installation")
    valid = not (note_error or error)
    return dict(**plan, current=current, mounted=queued, next=final,
                valid=valid, clean=not extra, redundant=extra, error=error or note_error,
                immediate=immediate, delayed=delayed, tests=[today, later],
                strict=valid and immediate and delayed and not extra)


def assess(e, records, table, app):
    def get(key, side=None):
        return records[f"{e.family}-{e.pair}-{e.side if side is None else side}-{key}"]

    note, err = decode(get("write"), write=True)
    other = 1 - e.side
    _, other_err = decode(get("write", other), write=True)
    # The other twin sees the identical cold input. Its original response is the
    # precommitted response for a note swap. Swaps do not add new inference calls.
    arms = dict(history=evaluate(e, app, table, get("history")),
                note=evaluate(e, app, table, get("note"), err),
                erased=evaluate(e, app, table, get("erased", 0)),
                swapped=evaluate(e, app, table, get("note", other), other_err))
    return dict(family=e.family, pair=e.pair, side=e.side, flip=SLOTS[e.flip], seed=e.seed,
                task=app.task, people=list(app.users), today=e.cold["today"],
                next_service=e.cold["next_service"], installed=e.cold["installed"],
                queued=e.cold["queued"], target=e.now, future=e.future, note=note or "",
                note_error=err, arms=arms)


def summarize(rows, arm):
    outcomes = [r["arms"][arm] for r in rows]
    pairs = defaultdict(dict)
    for row, result in zip(rows, outcomes):
        group = pairs[row["family"], row["seed"], row["pair"]]
        if row["side"] in group:
            raise ValueError("duplicate twin")
        group[row["side"]] = result["strict"]
    if not all(set(g) == {0, 1} for g in pairs.values()):
        raise ValueError("unpaired observations")
    counts = {k: sum(t[k] for t in outcomes)
              for k in ("strict", "immediate", "delayed", "valid", "clean")}
    invalid_notes = (sum(bool(r["note_error"]) for r in rows) if arm in ("note", "swapped")
                     else len(rows) - counts["valid"] if arm == "typed" else 0)
    return dict(n=len(rows), **counts, pairs=len(pairs), both=sum(all(g.values()) for g in pairs.values()),
                lost=sum(t["immediate"] and not t["delayed"] for t in outcomes),
                preserved=sum(t["immediate"] and t["delayed"] for t in outcomes),
                unnecessary=sum(not t["clean"] for t in outcomes),
                bad_notes=invalid_notes)


def contrast(rows, left, right):
    groups = defaultdict(list)
    for row in rows:
        a, b = [row["arms"][k]["strict"] for k in (left, right)]
        groups[row["family"]].append(int(b) - int(a))
    means = {k: sum(v) / len(v) for k, v in groups.items()}
    if len(means) < 2:
        raise ValueError("need distinct applications")
    total = sum(means.values())
    return dict(before=left, after=right, delta=total / len(means), families=means,
                improved=sum(v.count(1) for v in groups.values()),
                regressed=sum(v.count(-1) for v in groups.values()),
                leave_one_out={k: (total - v) / (len(means) - 1) for k, v in means.items()})


def score(records, table):
    apps = {name: build(name, 601) for name in APPS}
    rows = [assess(e, records, table, apps[e.family]) for e in panel(sample=True)]
    arms = {key: summarize(rows, key) for key in ARMS}
    if arms["erased"]["both"] or arms["erased"]["strict"] > len(rows) // 2:
        raise ValueError("identical response succeeded on incompatible twins")
    return dict(rows=rows, arms=arms, contrasts=[contrast(rows, a, b) for a, b in
                (("erased", "note"), ("note", "history"), ("swapped", "note"))])
