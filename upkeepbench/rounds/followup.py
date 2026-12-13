"""Exploratory sensitivity to three unused keys on a disposable preview."""
from __future__ import annotations

from pathlib import Path
import sys

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..upgrade.collect import save
from ..watch.study import read
from . import pilot, study
from .protocol import cases, desk_packet, schedule

WORK = Path("runs/rounds/compat")


def batches(source, table):
    """Return only first tries lacking the three ignored fields. No revised first actions."""
    pool = {c.key: c for c in cases()}
    groups = []
    for records, slots in zip(source["logs"], source["groups"], strict=True):
        todo = []
        for log, (key, phase) in zip(records, slots, strict=True):
            if phase != "desk" or len(log) != 1:
                continue
            val = parse(log[0]["raw"])
            c = pool[key]
            if (isinstance(val, dict) and set(val) == {"op", "today"} and val["op"] == "try"
                    and val["today"] in c.codes):
                todo.append((c, val["today"], desk_packet(c, table, val["today"])))
        if todo:
            groups.append(todo)
    return groups


def design(source, table):
    return dict(kind="Exploratory analysis after seeing omitted preview keys in the pilot.",
                pilot=hash_value(source), policy="Keep the original decisions and trial letter. Accept a "
                "try with exactly op and today, then obtain one independent final answer using the original "
                "preview response. No other omissions, overwrites or retries. Fresh context for each "
                "original affected group. All unaffected replies stay fixed. Report separately.",
                groups=[[dict(key=c.key, trial=letter, request=hash_value(packet))
                         for c, letter, packet in batch] for batch in batches(source, table)])


def replay(log, source, spec, table):
    if set(log) != {"design", "answers"} or canonical(log["design"]) != canonical(design(source, table)):
        raise ValueError("changed follow-up")
    answers = pilot.replay(source, spec, table)
    for batch, replies in zip(batches(source, table), log["answers"], strict=True):
        for (c, letter, packet), reply in zip(batch, replies, strict=True):
            if answers.plans[c.key].valid or not isinstance(reply, str):
                raise ValueError("ineligible continuation")
            # The original interpreter ignores these keys when previewing.
            first = canonical(dict(op="try", today=letter, routine=c.codes[0],
                                   preference="keep", connection="keep"))

            def respond(phase, body):
                if phase == "desk":
                    return first, "stop"
                if canonical(body) != canonical(packet):
                    raise ValueError("different preview")
                return reply, "stop"

            answers.plans[c.key] = schedule(c, table, respond)
    return answers


def main():
    spec, table = study.load()
    source = read(study.ROOT / "pilot.json")
    op = sys.argv[1]
    path = WORK / "spec.json"
    if op == "prepare":
        save(path, design(source, table))
    stored = read(path)
    if canonical(stored) != canonical(design(source, table)):
        raise ValueError("changed decision")
    groups = batches(source, table)
    if op == "prepare":
        print([len(g) for g in groups])
    elif op == "export":
        log = dict(design=stored, answers=[read(WORK / f"{i}.json") for i in range(len(groups))])
        replay(log, source, spec, table)
        save(Path(sys.argv[2]), log)
    else:
        number = int(op)
        group = groups[number]
        if sys.argv[2:] == ["step"]:
            data = parse(sys.stdin.read())
            if not isinstance(data, list) or len(data) != len(group):
                raise ValueError("missing responses")
            save(WORK / f"{number}.json", list(map(canonical, data)))
            print("CLOSED")
        else:
            for i, (_, _, packet) in enumerate(group):
                print(i+1, packet["messages"][0]["content"])
                print(packet["messages"][1]["content"])


if __name__ == "__main__":
    main()
