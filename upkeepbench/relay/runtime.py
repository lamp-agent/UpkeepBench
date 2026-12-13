"""Run pinned Relay installations in Docker, or verify an ordered offline ledger."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from ..lab.catalog import hash_value
from ..lab.execute import IMAGE
from ..lab.guest import canonical, parse
from ..lab.spec import LAYERS
from ..upgrade.runtime import run_pinned
from .catalog import NAMES, module


@lru_cache(maxsize=1)
def _guest_digest():
    path = Path(__file__).parents[1] / "upgrade" / "guest.py"
    return sha256(path.read_text(encoding="utf8").encode()).hexdigest()


def _source(item):
    name, version, files, requests = item
    if name not in NAMES or type(version) is not int or version not in (0, 1):
        raise ValueError("unknown service or worker")
    if (
        not isinstance(files, dict)
        or set(files) != set(LAYERS)
        or not all(isinstance(text, str) for text in files.values())
        or not isinstance(requests, list)
        or not requests
        or not all(isinstance(job, dict) for job in requests)
    ):
        raise ValueError("expected an installation and nonempty request list")
    app = module(name)
    label = app.PAIR[version]
    return dict(
        name=name,
        version=version,
        image=IMAGE,
        guest=_guest_digest(),
        wheel=label,
        sha256=app.LOCK[label][2],
        inputs=hash_value([files, requests]),
        count=len(requests),
    )


def _detail(text):
    """Retain the exception name and a bounded diagnostic without paths or object addresses."""
    if not isinstance(text, str) or not text.strip():
        return "skill failed"
    label, _, message = text.strip().splitlines()[-1].partition(":")
    if not re.fullmatch(r"[a-zA-Z_]\w*(?:\.\w+)*", label):
        return "skill failed"
    message = re.sub(r"0x[0-9a-fA-F]+", "<address>", " ".join(message.split()))
    if not message or "/" in message or "\\" in message:
        return label[:180]
    return (label + ": " + message)[:180].rstrip(": ")


def _normalize(row):
    if isinstance(row, dict):
        if set(row) == {"value"}:
            return parse(canonical(row))
        if set(row) == {"error"} and row["error"] in (
            "oversize output",
            "invalid output JSON",
            "invalid UTF-8",
        ):
            return row.copy()
        if row.get("error") == "skill failed" and set(row) <= {"error", "detail"}:
            return dict(error="skill failed", detail=_detail(row.get("detail")))
        if row.get("error") == "timeout":
            raise RuntimeError("skill timeout, incomplete run")
    raise RuntimeError("unexpected worker response")


def _record(source, rows):
    if not isinstance(rows, list) or len(rows) != source["count"]:
        raise RuntimeError("incomplete worker results")
    outputs = [_normalize(row) for row in rows]
    return dict(source=source, outputs=outputs, digest=hash_value([source, outputs]))


def _verify(source, record):
    if (
        not isinstance(record, dict)
        or set(record) != {"source", "outputs", "digest"}
        or canonical(record["source"]) != canonical(source)
    ):
        raise ValueError("ledger source or order changed")
    try:
        expected = _record(source, record["outputs"])
    except RuntimeError as exc:
        raise ValueError("invalid ledger outcomes") from exc
    if canonical(record) != canonical(expected):
        raise ValueError("inconsistent ledger record")
    return expected


def _save(path, record):
    # A crash while writing a large output must not leave a valid-looking prefix.
    with NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(canonical(record))
    temp.replace(path)


class Runtime:
    """A single replay or collection. Count unique installations in first-use order."""

    def __init__(self, cache: Path | None = None, *, records=None, workers=3, resume: Path | None = None):
        if type(workers) is not int or workers < 1:
            raise ValueError("expected positive worker count")
        if records is not None and (not isinstance(records, list) or resume is not None):
            raise ValueError("supply an ordered ledger or a local resume directory")
        self.cache = Path(cache) if cache is not None else Path("runs/wheels")
        self.workers = workers
        self.resume = Path(resume) if resume is not None else None
        if self.resume is not None:
            self.resume.mkdir(parents=True, exist_ok=True)
        self._records = deepcopy(records)
        self._seen = {}
        self._lock = Lock()

    def _run(self, entry):
        source, item = entry
        path = self.resume / (hash_value(source) + ".json") if self.resume is not None else None
        if path is not None and path.exists():
            return _verify(source, parse(path.read_bytes()))
        name, version, files, requests = item
        app = module(name)
        rows = run_pinned([app.PAIR[version]], app.LOCK, files, requests, self.cache)
        result = _record(source, rows)
        if path is not None:
            _save(path, result)
        return result

    def batch(self, items):
        """Preserve request order and caller visibility boundaries, including duplicates."""
        with self._lock:
            keys, pending = [], {}
            for original in items:
                item = deepcopy(original)
                source = _source(item)
                key = hash_value(source)
                keys.append(key)
                if key not in self._seen:
                    pending.setdefault(key, (source, item))
            if self._records is not None:
                start = len(self._seen)
                if start + len(pending) > len(self._records):
                    raise ValueError("ledger ended before requested inputs")
                fresh = [
                    _verify(source, self._records[i]) for i, (source, _) in enumerate(pending.values(), start)
                ]
            elif pending:
                with ThreadPoolExecutor(max_workers=self.workers) as pool:
                    fresh = list(pool.map(self._run, pending.values()))
            else:
                fresh = []
            self._seen.update(zip(pending, fresh, strict=True))
            return [deepcopy(self._seen[key]["outputs"]) for key in keys]

    def export(self):
        with self._lock:
            if self._records is not None and len(self._seen) != len(self._records):
                raise ValueError("unused ledger records")
            return deepcopy(list(self._seen.values()))

    def counts(self):
        with self._lock:
            return dict(
                containers=len(self._seen), jobs=sum(r["source"]["count"] for r in self._seen.values())
            )
