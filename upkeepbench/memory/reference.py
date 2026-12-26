"""Small executable specification of the memory study's five file operations.

This code handles only the controlled transcripts in this experiment. It is
independent of the guest module. Every archived file transition can be compared
with a prediction, including requests that simply reopen a workspace.
"""

from __future__ import annotations

import json

from ..lab.guest import canonical, parse
from . import storage

LATEST = "memory/.cursor"
PROCESSED = "memory/.dream_cursor"
STAMP = "2026-01-01 00:00"


def predict(side, request):
    """Compute a file snapshot and reads from input bytes, without an upstream checkout."""
    if side not in ("before", "after") or set(request) != {"files", "ops", "limit"}:
        raise ValueError("unsupported reference request")
    data = dict(request["files"])
    capacity = request["limit"]
    if type(capacity) is not int or capacity not in (0, 2):
        raise ValueError("reference mode supports only the study's fixed capacities")
    if data and set(data) != storage.FILES:
        raise ValueError("incomplete initial file set")
    events = [parse(line) for line in data.get(storage.HISTORY, "").splitlines()]
    latest = int(data.get(LATEST, "0"))
    processed = int(data.get(PROCESSED, "0"))
    for op in request["ops"]:
        if not isinstance(op, dict) or len(op) != 1:
            raise ValueError("expected one memory operation")
        name, value = next(iter(op.items()))
        if name in ("write_memory", "write_user") and isinstance(value, str):
            if "\r" in value:
                raise ValueError("use LF line endings in memory text")
            data[storage.MEM if name == "write_memory" else storage.USER] = value
        elif name == "append" and isinstance(value, str):
            latest += 1
            events.append({"cursor": latest, "timestamp": STAMP, "content": value})
        elif name == "cursor" and type(value) is int and processed <= value <= latest:
            processed = value
        elif name == "compact" and value is True:
            if capacity:
                cutoff = latest - capacity
                if side == "after":
                    cutoff = min(cutoff, processed)
                events = [entry for entry in events if entry["cursor"] > cutoff]
        else:
            raise ValueError("unsupported operation in memory reference")
    data[LATEST] = str(latest)
    data[PROCESSED] = str(processed)
    data[storage.HISTORY] = "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events)
    if set(data) != storage.FILES:
        raise ValueError("reference transaction did not initialize all files")
    paths = sorted(data)
    return {
        "paths": paths,
        "bodies": [data[path] for path in paths],
        "memory": data[storage.MEM],
        "user": data[storage.USER],
        "cursor": processed,
        "latest": latest,
        "pending": [row["content"] for row in events if row["cursor"] > processed],
        "retained": [row["cursor"] for row in events],
    }


class Simulator(storage.Store):
    """Keep the same transaction keys and coordinator, and replace only the file worker."""

    def __init__(self):
        # An empty archive avoids loading source modules. There is no live fallback.
        super().__init__(archive={"blobs": {}, "transitions": {}})
        self.reference = None

    def _get(self, key, side, data):
        return predict(side, data)


def verify(store):
    """Check every consumed response, including exact file text and read-only results."""
    total = store.complete()
    if store.requests.keys() != store.views.keys():
        raise ValueError("incomplete request list")
    for key, (side, request) in store.requests.items():
        if canonical(predict(side, request)) != canonical(store.views[key]):
            raise ValueError(f"file observation differs from reference: {key}")
    return total
