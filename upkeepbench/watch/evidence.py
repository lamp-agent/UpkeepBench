"""Content-addressed synthetic job outcomes. Reading evidence never executes a candidate."""
from __future__ import annotations

from threading import Lock

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from .protocol import receipt


def normalize(row):
    if set(row) == {"value"}:
        return row
    if "error" not in row or not isinstance(row["error"], str):
        raise ValueError("unexpected result")
    # Preserve exactly the error information the agent received. Do not distribute full traces.
    return {"error": row["error"], "detail": receipt(row)[len(row["error"]):].lstrip()}


def lookup(family, version, files, requests):
    return hash_value([family, version, files, requests])


class Recorder:
    def __init__(self, run):
        self.run = run
        self.entries = {}
        self.lock = Lock()

    def __call__(self, family, version, files, requests):
        key = lookup(family, version, files, requests)
        raw = self.run(family, version, files, requests)
        rows = [normalize(r) for r in raw]
        if len(rows) != len(requests) or list(map(receipt, rows)) != list(map(receipt, raw)):
            raise RuntimeError("evidence changed a receipt")
        with self.lock:
            if canonical(self.entries.setdefault(key, rows)) != canonical(rows):
                raise RuntimeError("nondeterministic execution for identical input")
        return rows

    def export(self):
        return dict(sorted(self.entries.items()))


class Recorded:
    def __init__(self, entries):
        self.entries = entries
        self.seen = set()
        self.lock = Lock()

    def __call__(self, family, version, files, requests):
        key = lookup(family, version, files, requests)
        rows = self.entries.get(key)
        if (not isinstance(rows, list) or len(rows) != len(requests)
                or canonical(rows) != canonical([normalize(r) for r in rows])):
            raise ValueError("missing or malformed service evidence")
        with self.lock:
            self.seen.add(key)
        return rows

    def finish(self):
        if self.seen != self.entries.keys():
            raise ValueError("unconsumed service evidence")
