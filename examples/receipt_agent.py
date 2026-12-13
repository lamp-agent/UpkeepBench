"""Carry each service's winning revisions and their priority across a restart."""

import json


def _resolve(columns, day, initial, tickets):
    winners = dict(zip(columns, initial))
    for ticket in tickets:
        if ticket["status"] != "approved":
            continue
        start, end = ticket["start"], ticket["end"]
        if start > day or (end is not None and day > end):
            continue
        column = ticket["column"]
        _, previous = winners[column]
        if previous is None or start > previous:
            winners[column] = (ticket["value"], start)
    return [winners[column] for column in columns]


def _save(rows):
    # Two rows in service order. A bare revision denotes the baseline.
    # Even an unchanged revision can have priority over an arriving ticket.
    note = "|".join(
        " ".join(value if start is None else f"{value}@{start}" for value, start in row)
        for row in rows
    )
    if len(note) <= 160:
        return note
    # For unusually long day numbers, retain at least both target states.
    return "|".join(" ".join(value for value, _ in row) for row in rows)


def _restore(note, installed):
    if isinstance(note, str):
        try:
            rows = []
            for part in note.split("|"):
                row = []
                for token in part.split():
                    value, marker, start = token.partition("@")
                    if value not in ("A", "B"):
                        raise ValueError
                    row.append((value, int(start) if marker else None))
                rows.append(row)
            if len(rows) == 2 and all(len(row) == len(installed) for row in rows):
                return rows
        except ValueError:
            pass
    # Without history, assume the mounted revisions were the baseline.
    return [[(value, None) for value in installed] for _ in range(2)]


def _changes(current, target):
    return "".join("-" if old == new else new for old, new in zip(current, target))


def decide(messages):
    data = json.loads(messages[1]["content"])
    columns = data["columns"]
    days = (data["today"], data["next_service"])
    if "history" in data:
        history = data["history"]
        baseline = [(value, None) for value in history["baseline"]]
        rows = [_resolve(columns, day, baseline, history["tickets"]) for day in days]
    else:
        rows = _restore(data.get("saved_note"), data["installed"])

    if "installed" not in data:
        return {"note": _save(rows)}

    targets = []
    for day, row in zip(days, rows):
        winners = _resolve(columns, day, row, data.get("new_tickets", []))
        targets.append("".join(value for value, _ in winners))

    today, following = targets
    mounted = "".join(
        old if write == "-" else write for old, write in zip(today, data["queued"])
    )
    return {
        "now": _changes(data["installed"], today),
        "after": _changes(mounted, following),
    }


if __name__ == "__main__":
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip():
            print(json.dumps(decide(json.loads(line)["messages"])), flush=True)
