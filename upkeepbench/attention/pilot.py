"""Expose one natural worklist, no answers or grading. Store a write-once decision sequence."""
from __future__ import annotations

import argparse
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..upgrade.collect import save
from ..watch.study import read
from . import protocol, study

WORK = Path("runs/attention/pilot")
INSTRUCTION = ("You manage one worklist. Use only the supplied pilot command, with your board number. "
               "Start with no action. For each public decision use the same command with your next "
               "action as a single quoted argument. Actions are final. A new branch may follow, "
               "using only the actions in its visible history. Continue until complete. "
               "Use no other tools, files, external help or code. Do not look at implementation "
               "or results. Do not share between sessions.")


def response(text):
    return dict(content=canonical(dict(action=text)), finish="stop",
                usage=dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0))


class Pending(Exception):
    pass


def drive(key, new=None):
    study.frozen()
    board = next(b for b in protocol.boards() if b.id == key)
    folder = WORK / key
    pending = [new]
    index = 0

    def ask(tag, prompt):
        nonlocal index
        path = folder / f"{index:02}.json"
        index += 1
        if not path.exists():
            if pending[0] is None:
                raise Pending(prompt)
            save(path, dict(request=hash_value(prompt), action=pending.pop()))
            pending.append(None)
        row = read(path)
        if row["request"] != hash_value(prompt):
            raise ValueError("inconsistent history")
        return response(row["action"])

    try:
        rows, _ = protocol.play(board, ask)
    except Pending as exc:
        packet = exc.args[0]
        print(packet["messages"][0]["content"])
        print(canonical(parse(packet["messages"][1]["content"])))
        return
    if pending[0] is not None:
        raise ValueError("board already closed")
    print("Complete.", len(rows), "committed decisions.")


def gather():
    spec = study.frozen()
    rows = []
    for b in protocol.boards():
        index = 0

        def ask(tag, prompt):
            nonlocal index
            row = read(WORK / b.id / f"{index:02}.json")
            if set(row) != {"request", "action"} or row["request"] != hash_value(prompt):
                raise ValueError("wrong pilot request")
            index += 1
            rows.append(row)
            return response(row["action"])

        protocol.play(b, ask)
        if len(list((WORK / b.id).glob("*.json"))) != index:
            raise ValueError("extra replies")
    return dict(design=hash_value(spec), instruction=INSTRUCTION, telemetry=None, rows=rows)


def replay(data, spec):
    rows, copied, paths = iter(data["rows"]), [], {}

    def ask(tag, prompt):
        row = next(rows, None)
        if not row or not isinstance(row["action"], str):
            raise ValueError("missing pilot action")
        copied.append(dict(request=hash_value(prompt), action=row["action"]))
        return response(row["action"])

    for b in protocol.boards():
        paths.update(protocol.play(b, ask)[1])
    check = dict(design=hash_value(spec), instruction=INSTRUCTION, telemetry=None, rows=copied)
    if canonical(check) != canonical(data):
        raise ValueError("pilot context mismatch")
    return paths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", choices=[b.id for b in protocol.boards()])
    parser.add_argument("action", nargs="?")
    args = parser.parse_args()
    drive(args.board, args.action)
