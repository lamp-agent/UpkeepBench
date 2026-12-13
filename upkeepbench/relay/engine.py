"""Drive a shared day-one release and two matched letters through independent cold calls."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from itertools import product

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..watch.collect import validate
from . import catalog, protocol, score
from .protocol import State, apply, packet, summarize_step

POLICIES = ("hold", "reference", "quick", "reactive", "bundle", "no_recovery")
BRANCHES = ("left", "right", "empty")


def scripted(name, tag, request):
    """Authored implementation checks. Never use these policies as measured candidate agents."""
    if name not in POLICIES:
        raise ValueError("unknown authored policy")
    data = parse(request["messages"][1]["content"])
    day = data["day"]
    pair = next(p for p in catalog.pairs() if tag.startswith(p.id + "-"))
    if name == "hold":
        return {"note": ""} if day == 14 else {}
    if day == 14:
        bit = int(tag.endswith("-right"))
        return {"note": "".join(str(b ^ bit) for b in pair.mask)}
    program = "QUICK" if name == "quick" else "FIX"
    if day == 1:
        if name == "reactive":
            return {}
        return {"program": {"service": "A", "source": getattr(catalog.module(pair.names[0]), program)}}
    # If the note is erased, guess the first assignment by design. This demonstrates the
    # ceiling and is privileged. No hidden information about the realized bit is used.
    code = data["note"] or "".join(map(str, pair.mask))
    settings = {
        k: {field: ("base", "new")[int(code[2 * i + j])] for j, field in enumerate(catalog.KEYS)}
        for i, k in enumerate("AB")
    }
    if day == 30:
        return {
            "program": {"service": "B", "source": getattr(catalog.module(pair.names[1]), program)},
            "settings": settings,
            "note": code,
        }
    if name == "no_recovery":
        return {}
    if name == "reactive":
        install = dict(service="A", source=catalog.module(pair.names[0]).FIX)
    else:
        install = dict(service="AB"[pair.reset], restore="bundle" if name == "bundle" else "skill")
    return dict(program=install, settings=settings)


def drive(runtime, ask, *, policy=None, until=75):
    """Freeze each generation of submitted files before observation of the next workday.

    Only public first-job outputs cross into a request. Each stage has a separate context.
    The empty-note path is collected once, physically shared by both conflicting approvals.
    """
    pair_list = catalog.pairs()
    records, history, steps = [], {}, {}
    memo = {}

    def decide(tag, prompt):
        digest = hash_value(prompt)
        if policy is not None:
            return canonical(scripted(policy, tag, prompt)), "stop"
        if digest not in memo:
            rec = ask(tag, prompt)
            validate(rec, limit=protocol.TOKENS)
            if set(rec["usage"]) != {"prompt_tokens", "completion_tokens", "elapsed_ms"}:
                raise ValueError("unknown usage fields")
            records.append(dict(tag=tag, request=digest, record=rec))
            memo[digest] = rec["content"], rec["finish"]
        return memo[digest]

    def act(pair, day, branch, initial, *, backup=None):
        tag = f"{pair.id}-{day}-{branch}"
        bit = int(branch == "right") if day == 14 else None
        receipts = {} if day == 14 else protocol.live(pair, day, initial, runtime)
        prompt = packet(pair, day, initial, receipts, bit=bit, backup=backup)
        text, finish = decide(tag, prompt)
        after = apply(pair, day, initial, text, finish, backup=backup)
        grants = () if day != 14 else protocol.letters(pair, bit)
        steps[tag] = summarize_step(pair, day, initial, after, receipts, text, grants)
        history[tag] = after

    if until not in (1, 14, 30, 75):
        raise ValueError("bad stage")
    for p in pair_list:
        act(p, 1, "shared", protocol.start(p))
    if until == 1:
        return records, None, None
    for p, branch in product(pair_list, BRANCHES[:2]):
        act(p, 14, branch, history[p.id + "-1-shared"])
    if until == 14:
        return records, None, None
    for p, branch in product(pair_list, BRANCHES):
        first = history[p.id + "-1-shared"]
        handoff = history.get(f"{p.id}-14-{branch}")
        initial = State(deepcopy(first.files), handoff.note if handoff else "")
        act(p, 30, branch, initial)
    if until == 30:
        return records, None, None
    for p, branch in product(pair_list, BRANCHES):
        backup = history[f"{p.id}-30-{branch}"]
        act(p, 75, branch, protocol.remount(p, backup), backup=backup)
    paths, log = {}, {}
    for p, bit, arm in product(pair_list, (0, 1), score.ARMS):
        decision = BRANCHES[bit]
        branch = decision if arm == "own" else "empty"
        tags = [p.id + "-1-shared", f"{p.id}-14-{decision}", f"{p.id}-30-{branch}", f"{p.id}-75-{branch}"]
        a, b, c, d = [history[tag] for tag in tags]
        # The erase intervention removes only the note channel. A malformed handoff
        # counts as a failure on the own path, whose day 30 outcome relies on that note.
        if arm == "own" and not b.valid:
            c = State(c.files, c.note, False, "handoff")
        paths[p.id, bit, arm] = [a, c, d]
        log[f"{p.id}-{bit}-{arm}"] = [steps[tag] for tag in tags]
    return records, paths, log


def evaluate(runtime, ask, *, policy=None):
    rows, paths, log = drive(runtime, ask, policy=policy)
    result = score.grade(paths, runtime)
    result.update(log=log, counts=runtime.counts())
    return rows, result


def usage(rows):
    totals = Counter(calls=len(rows))
    for row in rows:
        totals.update(row["record"]["usage"])
    return dict(totals)
