"""Trusted local facilitator for small batches. Give participants only the rendered observations.

This is a convention for cooperative testing, NOT an isolation mechanism. Do not give
untrusted participants filesystem access. Relay their JSON through a trusted host.
"""
from __future__ import annotations

from pathlib import Path
from random import Random
import secrets
import sys

from ..lab.catalog import hash_value
from ..lab.guest import parse, canonical
from ..upgrade.collect import save
from ..watch.study import read
from .protocol import GUIDE, Session, cases
from .study import load, sessions

WORK = Path("runs/dispatch/pilot")


def keyname(key):
    return "-".join(map(str, key))


def schedule():
    # All three members of a batch have different services.
    all_cases = list(cases())
    rng = Random("dispatch/pilot")
    services = list(dict.fromkeys(c.name for c in all_cases))
    order = {}
    for n in services:
        heads = [(n, a, "first", 0) for a in (0, 1)]
        tails = [(n, a, "own", d) for a in (0, 1) for d in (0, 1)]
        rng.shuffle(heads)
        rng.shuffle(tails)
        order[n] = heads + tails
    batches = []
    for i in range(6):
        rng.shuffle(services)
        for j in range(0, len(services), 3):
            batches.append([order[n][i] for n in services[j:j+3]])
    return batches


def restore(task, log):
    if not isinstance(log, list):
        raise ValueError("expected action log")
    for row in log:
        if (set(row) != {"view", "action"} or row["view"] != hash_value(task.view())
                or not isinstance(row["action"], str)):
            raise ValueError("inconsistent transcript")
        task.step(row["action"])


def replay(archive, spec, ledger):
    if (set(archive) != {"design", "groups", "logs"} or archive["design"] != hash_value(spec)
            or canonical(archive["groups"]) != canonical(schedule())):
        raise ValueError("wrong pilot setup")
    used = set()

    def run(task, key):
        name = keyname(key)
        restore(task, archive["logs"][name])
        used.add(name)

    result = sessions(ledger, run, arms=("own",))
    if used != set(archive["logs"]):
        raise ValueError("extra sessions")
    return result


def state(folder):
    history = [read(path) for path in sorted(folder.glob("round-*.json"))]
    return history[-1] if history else [[], [], []]


def folder_for(num):
    return WORK / str(num)


def archive(spec, count):
    logs = {}
    for i, batch in enumerate(schedule()[:count]):
        for key, log in zip(batch, state(folder_for(i)), strict=True):
            logs[keyname(key)] = log
    return dict(groups=schedule(), design=hash_value(spec), logs=logs)


def desk(num, actions, ledger):
    batch = schedule()[num]
    folder = folder_for(num)
    logs = state(folder)
    source = archive(None, 8)["logs"] if num >= 8 else {}
    if actions is not None and (not isinstance(actions, list) or len(actions) != 3):
        raise ValueError("expected three entries")
    result = []
    for i, key in enumerate(batch):
        case = next(c for c in cases() if (c.name, c.consent) == key[:2])
        task = Session(case, ledger)
        if num >= 8:
            restore(task, source[keyname((*key[:2], "first", 0))])
            if not task.done:
                raise ValueError("incomplete prefix")
            task = Session(case, ledger, installed=case.mount(task.end, key[3]), note=task.saved)
        restore(task, logs[i])
        if actions is not None:
            if task.done:
                if actions[i] is not None:
                    raise ValueError("closed slot")
            else:
                text = canonical(actions[i])
                logs[i].append(dict(view=hash_value(task.view()), action=text))
                task.step(text)
        result.append(None if task.done else task.view())
    if actions is not None:
        turn = len(list(folder.glob("round-*.json")))
        if turn >= 4:
            raise ValueError("closed batch")
        save(folder / f"round-{turn}.json", logs)
    return result


def main():
    spec, ledger = load()
    op = sys.argv[1]
    path = WORK / "assignment.json"
    if op == "prepare":
        save(path, dict(design=hash_value(spec), tokens=[secrets.token_hex(5) for _ in schedule()]))
    info = read(path)
    if info["design"] != hash_value(spec):
        raise ValueError("session changed")
    if op in ("prepare", "return"):
        if op == "return":
            for num in range(8):
                if any(desk(num, None, ledger)):
                    raise ValueError("incomplete first pass")
        print(info["tokens"][:8] if op == "prepare" else info["tokens"][8:])
    elif op == "export":
        data = archive(spec, len(schedule()))
        replay(data, spec, ledger)
        save(Path(sys.argv[2]), data)
    else:
        i = info["tokens"].index(op)
        actions = parse(sys.stdin.read()) if sys.argv[2:] == ["step"] else None
        if actions is None:
            print(GUIDE)
        for k, view in enumerate(desk(i, actions, ledger), 1):
            print(k, canonical(view) if view else "CLOSED")


if __name__ == "__main__":
    main()
