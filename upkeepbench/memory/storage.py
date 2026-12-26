"""Replay verified native file transitions. A policy response is never cached by message."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from ..incidents import catalog, runtime, sources, study
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse

HERE = Path(__file__).resolve().parent
PROBE = HERE / "store_probe.py"
BACKEND = "nano-memory"
MEM = "memory/MEMORY.md"
USER = "USER.md"
HISTORY = "memory/history.jsonl"
FILES = {MEM, USER, HISTORY, "memory/.cursor", "memory/.dream_cursor"}
FIELDS = {"paths", "bodies", "cursor", "latest", "memory", "user", "pending", "retained"}


def backend():
    items, doc, _, _ = study.load()
    inc = items[BACKEND]
    probe = catalog.Incident(inc.spec, PROBE.read_text(encoding="utf8"), "python")
    lock = doc["incidents"][BACKEND]["files"]
    identity = {
        "incident": BACKEND,
        "worker": runtime.worker_spec("python"),
        "probe": probe.identity["probe"],
        "sources": hash_value(lock),
        "commits": {s: inc.spec[s] for s in catalog.SIDES},
    }
    return probe, lock, identity


def content_digest(body):
    return sha256(body.encode("utf8")).hexdigest()


def disk(view):
    return dict(zip(view["paths"], view["bodies"], strict=True))


def verify(view):
    """Cross-check the guest's own reads against the files it actually left."""
    if not isinstance(view, dict) or set(view) != FIELDS:
        raise ValueError("incomplete native read")
    catalog.validate_observation(view)
    if (
        view["paths"] != sorted(FILES)
        or not isinstance(view["bodies"], list)
        or len(view["bodies"]) != len(FILES)
        or not all(isinstance(t, str) for t in view["bodies"])
    ):
        raise ValueError("unexpected memory files")
    data = disk(view)
    history = [parse(line) for line in data[HISTORY].splitlines()]
    cursors = [row["cursor"] for row in history]
    if (
        not cursors
        or any(type(n) is not int or n < 1 for n in cursors)
        or cursors != sorted(set(cursors))
    ):
        raise ValueError("bad history sequence")
    marker = int(data["memory/.dream_cursor"])
    if not 0 <= marker <= cursors[-1] or int(data["memory/.cursor"]) != cursors[-1]:
        raise ValueError("bad progress counter")
    expected = {
        "user": data[USER],
        "memory": data[MEM],
        "retained": cursors,
        "cursor": marker,
        "latest": cursors[-1],
        "pending": [e["content"] for e in history if e["cursor"] > marker],
    }
    if canonical(expected) != canonical({k: view[k] for k in expected}):
        raise ValueError("native reads differ from stored files")
    return view


def pack(rows):
    """Intern identical file bodies, retaining all observed cursors and pending records."""
    blobs, entries = {}, {}
    for key, row in sorted(rows.items()):
        verify(row)
        files = {path: content_digest(text) for path, text in disk(row).items()}
        blobs.update({files[p]: t for p, t in disk(row).items()})
        entries[key] = {
            "files": files,
            **{k: row[k] for k in ("latest", "retained", "cursor", "pending")},
        }
    return {"blobs": blobs, "transitions": entries}


def unpack(record):
    if not isinstance(record, dict) or set(record) != {"blobs", "transitions"}:
        raise ValueError("malformed storage archive")
    if not all(isinstance(x, dict) for x in record.values()):
        raise ValueError("malformed storage tables")
    blobs = record["blobs"]
    if any(not isinstance(v, str) or content_digest(v) != k for k, v in blobs.items()):
        raise ValueError("changed storage blob")
    used = set()
    result = {}
    for key, row in record["transitions"].items():
        if not isinstance(row, dict) or set(row) != {"files", "cursor", "latest", "retained", "pending"}:
            raise ValueError("unexpected transition fields")
        files = row["files"]
        if (
            not isinstance(files, dict)
            or set(files) != FILES
            or any(k not in blobs for k in files.values())
        ):
            raise ValueError("incomplete storage snapshot")
        used.update(files.values())
        result[key] = verify(
            {
                "paths": sorted(files),
                "bodies": [blobs[files[p]] for p in sorted(files)],
                "memory": blobs[files[MEM]],
                "user": blobs[files[USER]],
                **{k: v for k, v in row.items() if k != "files"},
            }
        )
    if used != set(blobs):
        raise ValueError("unreferenced blob")
    return result


class Store:
    """Cache only deterministic, isolated file I/O by revision, all bytes and operations."""

    def __init__(self, *, archive=None, source_cache=catalog.CACHE, cache=None):
        self.probe, self.lock, self.identity = backend()
        self.reference = None if archive is None else unpack(archive)
        self.sources = None
        self.cache = cache
        if archive is None:
            self.sources = sources.materialize(self.probe, source_cache, self.lock)
        self.views = {}
        self.requests = {}
        self.locks = [threading.Lock() for _ in range(61)]

    def apply(self, initial, *ops, side="after", limit=2):
        if side not in catalog.SIDES or type(limit) is not int or limit < 0:
            raise ValueError("unknown memory store or history limit")
        data = {"files": disk(initial) if initial else {}, "ops": list(ops), "limit": limit}
        key = hash_value([self.identity, side, data])
        with self.locks[int(key[:6], 16) % len(self.locks)]:
            if key not in self.views:
                row = self._get(key, side, data)
                self.requests[key] = (side, data)
                self.views[key] = verify(row)
            return deepcopy(self.views[key])

    def cold(self, initial, *ops, side="after", limit=2):
        """Use a separate no-operation process to read each committed workspace."""
        committed = self.apply(initial, *ops, side=side, limit=limit)
        if not ops:
            return committed
        reloaded = self.apply(committed, side=side, limit=limit)
        if canonical(committed) != canonical(reloaded):
            raise ValueError("clean restart changed a committed workspace")
        return reloaded

    def _get(self, key, side, data):
        if self.reference is not None:
            if key not in self.reference:
                raise ValueError("native transition absent from evidence")
            return self.reference[key]
        path = self.cache / (key + ".json") if self.cache is not None else None
        if path is not None and path.is_file():
            return parse(path.read_bytes())
        row = runtime.run(self.probe, self.sources[side], data)
        verify(row)
        if path is not None:
            study.save(path, row)
        return row

    def complete(self):
        if self.reference is not None and self.reference.keys() != self.views.keys():
            raise ValueError("unused native transition")
        return len(self.views)

    def rerun(self, source_cache, workers):
        self.complete()
        files = sources.materialize(self.probe, source_cache, self.lock)

        def check(key):
            side, request = self.requests[key]
            actual = runtime.run(self.probe, files[side], request)
            if canonical(verify(actual)) != canonical(self.views[key]):
                raise ValueError(f"native transition changed: {key}")

        with ThreadPoolExecutor(workers) as pool:
            for _ in pool.map(check, sorted(self.requests)):
                pass
        return len(self.views)
