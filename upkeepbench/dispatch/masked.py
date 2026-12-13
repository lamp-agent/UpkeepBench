"""Exploratory erasure of the pilot notes, conditional on correct first installations."""
from __future__ import annotations

from pathlib import Path
from random import Random
import secrets
import sys

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..upgrade.collect import save
from ..watch.study import read
from . import pilot, study
from .catalog import APPS
from .protocol import GUIDE, Session

WORK = Path("runs/dispatch/masked")


def schedule():
    rng = Random("dispatch/masked")
    names = list(APPS)
    bit = {n: rng.randrange(2) for n in names}
    groups = []
    for arm in (0, 1):
        rng.shuffle(names)
        groups.extend([[(n, bit[n] ^ arm) for n in names[j:j+3]] for j in range(0, len(names), 3)])
    return groups


def design(source):
    return dict(pilot=hash_value(source), groups=schedule(),
                motivation="Exploratory calibration after the own-note pilot reached 48/48.",
                protocol="Keep every actual first action fixed. For each service and mount, verify both "
                         "consent histories induce identical return observations when notes are removed. "
                         "Obtain one independent interactive answer for both. No prior contexts reused. "
                         "24 cold sessions in eight groups of three different services. No retry. "
                         "At most one consent history can pass in each pair.")


def build(source, spec, ledger):
    first, _ = pilot.replay(source, spec, ledger)
    returns = {}
    for n in APPS:
        for d in (0, 1):
            for side in (0, 1):
                prefix = first[n, side]
                c = prefix.case
                task = Session(c, ledger, installed=c.mount(prefix.end, d))
                returns[n, side, "erased", d] = task
            other = returns[n, 0, "erased", d]
            if (other.view() != task.view() or other.messages != task.messages
                    or other.target == task.target):
                raise ValueError("not a matched pair")
    return first, returns


def replay(data, source, spec, ledger):
    if (set(data) != {"spec", "logs"} or canonical(data["spec"]) != canonical(design(source))
            or len(data["logs"]) != 8):
        raise ValueError("different masking protocol")
    first, returns = build(source, spec, ledger)
    for group, logs in zip(schedule(), data["logs"], strict=True):
        for (name, drift), log in zip(group, logs, strict=True):
            for side in (0, 1):
                task = returns[name, side, "erased", drift]
                pilot.restore(task, log)
                if not task.done:
                    raise ValueError("unfinished review")
    return first, returns


def main():
    op = sys.argv[1]
    spec, ledger = study.load()
    source = read(study.ROOT / "pilot.json")
    path = WORK / "assignment.json"
    if op == "prepare":
        build(source, spec, ledger)
        save(path, dict(spec=design(source), keys=[secrets.token_hex(5) for _ in schedule()]))
        print(read(path)["keys"])
        return
    meta = read(path)
    if canonical(meta["spec"]) != canonical(design(source)):
        raise ValueError("changed pilot")
    if op == "export":
        data = dict(spec=meta["spec"], logs=[pilot.state(WORK / str(i)) for i in range(8)])
        replay(data, source, spec, ledger)
        save(Path(sys.argv[2]), data)
        return
    i = meta["keys"].index(op)
    folder = WORK / str(i)
    logs = pilot.state(folder)
    _, sessions = build(source, spec, ledger)
    step = sys.argv[2:] == ["step"]
    if step:
        actions = parse(sys.stdin.read())
        if not isinstance(actions, list) or len(actions) != 3:
            raise ValueError("need three entries")
    else:
        print(GUIDE)
    for j, (n, d) in enumerate(schedule()[i]):
        task = sessions[n, 0, "erased", d]
        pilot.restore(task, logs[j])
        if step and not task.done:
            text = canonical(actions[j])
            logs[j].append(dict(view=hash_value(task.view()), action=text))
            task.step(text)
        print(j + 1, "CLOSED" if task.done else canonical(task.view()))
    if step:
        turn = len(list(folder.glob("round-*.json")))
        if turn >= 4:
            raise ValueError("closed")
        save(folder / f"round-{turn}.json", logs)


if __name__ == "__main__":
    main()
