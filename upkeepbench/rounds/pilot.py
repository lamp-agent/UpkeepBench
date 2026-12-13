"""Cooperative batch relay. A trusted operator must isolate truly untrusted clients."""
from __future__ import annotations

from pathlib import Path
from random import Random
import secrets
import sys

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..upgrade.collect import save
from ..watch.study import read
from . import study
from .catalog import APPS
from .protocol import cases, decode, gate_packet, desk_packet, schedule

WORK = Path("runs/rounds/reader")


def batches():
    rng = Random("rounds/context/groups")
    groups = []
    for phase in ("ordinary", "reminder", "desk"):
        tasks = {}
        for n in APPS:
            if phase != "desk":
                items = [(c.key, cue) for c, cue in study.gates() if n == c.name and cue == phase]
            else:
                items = [(c.key, "desk") for c in cases() if n == c.name]
            rng.shuffle(items)
            tasks[n] = items
        services = list(APPS)
        for i in range(len(tasks[services[0]])):
            rng.shuffle(services)
            for start in (0, 4):
                groups.append([tasks[n][i] for n in services[start:start+4]])
    return groups


def next_packet(case, mode, table, events):
    packet = (desk_packet(case, table) if mode == "desk" else gate_packet(case, table, mode))
    for event in events:
        if (not packet or set(event) != {"request", "raw"} or not isinstance(event["raw"], str)
                or event["request"] != hash_value(packet)):
            raise ValueError("missing, changed or excessive action")
        a = decode(packet, event["raw"])
        packet = desk_packet(case, table, a["today"]) if a and a.get("op") == "try" else None
    return packet


def replay(archive, spec, table):
    if (set(archive) != {"design", "groups", "logs"} or archive["design"] != hash_value(spec)
            or canonical(archive["groups"]) != canonical(batches())):
        raise ValueError("different pilot protocol")
    lookup = {c.key: c for c in cases()}
    gates, plans = {}, {}
    for batch, logs in zip(batches(), archive["logs"], strict=True):
        for (key, mode), events in zip(batch, logs, strict=True):
            c = lookup[key]
            if next_packet(c, mode, table, events) is not None:
                raise ValueError("unfinished pilot")
            if mode == "desk":
                stream = iter(events)
                plans[key] = schedule(c, table, lambda phase, request: (next(stream)["raw"], "stop"))
            else:
                a = decode(gate_packet(c, table, mode), events[0]["raw"])
                gates[c.name, c.worker, mode] = a["decision"] if a else "invalid"
    return study.Decisions(gates, plans)


def history(i):
    folder = WORK / str(i)
    paths = sorted(folder.glob("step-*.json"))
    return read(paths[-1]) if paths else [[], [], [], []]


def display(i, table, actions=None):
    logs = history(i)
    if actions is not None and (not isinstance(actions, list) or len(actions) != 4):
        raise ValueError("expected four answers")
    lookup = {c.key: c for c in cases()}
    for j, (key, mode) in enumerate(batches()[i]):
        c = lookup[key]
        log = logs[j]
        packet = next_packet(c, mode, table, log)
        if actions is not None and packet:
            log.append(dict(request=hash_value(packet), raw=canonical(actions[j])))
            packet = next_packet(c, mode, table, log)
        if packet:
            print(j+1, packet["messages"][0]["content"])
            print(packet["messages"][1]["content"])
        else:
            print(j+1, "CLOSED")
    if actions is not None:
        folder = WORK / str(i)
        count = len(list(folder.glob("step-*.json")))
        if count >= 2:
            raise ValueError("closed")
        save(folder / f"step-{count}.json", logs)


def main():
    spec, table = study.load()
    op = sys.argv[1]
    file = WORK / "routing.json"
    if op == "prepare":
        save(file, dict(design=hash_value(spec), tickets=[secrets.token_hex(4) for _ in batches()]))
    info = read(file)
    if info["design"] != hash_value(spec):
        raise ValueError("changed study")
    if op == "prepare":
        for j in range(0, len(batches()), 8):
            print(*info["tickets"][j:j+8])
    elif op == "export":
        archive = dict(design=info["design"], groups=batches(), logs=[history(i) for i in range(len(batches()))])
        replay(archive, spec, table)
        save(Path(sys.argv[2]), archive)
    else:
        i = info["tickets"].index(op)
        display(i, table, parse(sys.stdin.read()) if sys.argv[2:] == ["step"] else None)


if __name__ == "__main__":
    main()
