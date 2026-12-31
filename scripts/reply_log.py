"""Bind local model replies to their original call positions and check the persisted prefix."""

from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager

from upkeepbench.incidents.study import save
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse


class ReplyLog:
    """Reuse each completed call at its original position only, including invalid replies."""

    def __init__(self, work, header):
        self.work = work
        self.header = header
        work.mkdir(parents=True, exist_ok=True)
        marker = work / "identity.json"
        self.db = work / "progress.sqlite"
        if not marker.exists() and any(p != self.db for p in work.iterdir()):
            raise ValueError("unidentified work directory")
        with self._writer() as db:
            if not marker.exists():
                db.execute("CREATE TABLE tip (size INTEGER, digest TEXT)")
                db.execute("INSERT INTO tip VALUES (0, ?)", (hash_value(self.header),))
                save(marker, self.header)
            self.rows = self._load(db)
        self.index = 0

    @contextmanager
    def _writer(self):
        # Hold one cross-process writer across the request and checkpoint.
        try:
            with closing(sqlite3.connect(self.db, timeout=0)) as db:
                db.execute("BEGIN IMMEDIATE")
                yield db
                db.commit()
        except sqlite3.Error as exc:
            raise ValueError(
                "progress unavailable or another writer is active"
            ) from exc

    def _load(self, db):
        marker = self.work / "identity.json"
        if canonical(parse(marker.read_bytes())) != canonical(self.header):
            raise ValueError("protocol, model, build or device changed")
        metadata = {marker.name, self.db.name, self.db.name + "-journal"}
        names = {p.name for p in self.work.iterdir()} - metadata
        if names != {f"{i:06}.json" for i in range(len(names))}:
            raise ValueError("replies must form a continuous prefix")
        rows = []
        previous = hash_value(self.header)
        for i in range(len(names)):
            item = parse((self.work / f"{i:06}.json").read_bytes())
            if (
                not isinstance(item, dict)
                or set(item) != {"request", "record", "digest"}
                or item["digest"]
                != hash_value([i, previous, item["request"], item["record"]])
            ):
                raise ValueError(f"damaged reply {i}")
            previous = item["digest"]
            rows.append(item)
        if db.execute("SELECT size,digest FROM tip").fetchall() != [
            (len(rows), previous)
        ]:
            raise ValueError("progress differs from the recorded prefix")
        return rows

    def take(self, request, fetch):
        i = self.index
        if i == len(self.rows):
            with self._writer() as db:
                previous = self.rows[-1]["digest"] if i else hash_value(self.header)
                if db.execute("SELECT size,digest FROM tip").fetchall() != [
                    (i, previous)
                ]:
                    raise ValueError("another writer updated the prefix")
                path = self.work / f"{i:06}.json"
                if path.exists():
                    raise ValueError("uncommitted reply, review the working directory")
                record = fetch()
                row = {
                    "request": request,
                    "record": record,
                    "digest": hash_value([i, previous, request, record]),
                }
                save(path, row)
                db.execute("UPDATE tip SET size=?,digest=?", (i + 1, row["digest"]))
            self.rows.append(row)
        item = self.rows[i]
        if item["request"] != request:
            raise ValueError(f"request changed at position {i}")
        self.index += 1
        return item["record"]

    def verify(self, calls=None):
        with self._writer() as db:
            if self.index != len(self.rows) or canonical(self.rows) != canonical(
                self._load(db)
            ):
                raise ValueError("trailing or changed records")
        if calls is not None:
            saved = [{k: r[k] for k in ("request", "record")} for r in self.rows]
            if canonical(calls) != canonical(saved):
                raise ValueError("reported responses differ from the journal")
