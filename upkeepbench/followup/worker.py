"""A small on-disk filing cabinet and reminder queue. No targets enter the worker."""

from __future__ import annotations

import sqlite3
import sys
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE defaults (run INTEGER, owner TEXT, service TEXT NOT NULL, value TEXT NOT NULL,
                       PRIMARY KEY(run, owner));
CREATE TABLE cabinet (run INTEGER, owner TEXT, document TEXT, folder TEXT NOT NULL,
                      PRIMARY KEY(run, owner, document));
CREATE TABLE queue (run INTEGER, owner TEXT, day INTEGER, minute INTEGER NOT NULL,
                    PRIMARY KEY(run, owner, day), CHECK(minute BETWEEN 0 AND 1439));
"""


def minutes(clock):
    time, meridiem = clock.split()
    hour, _, minute = time.partition(".")
    return (int(hour) % 12 + 12 * (meridiem == "pm")) * 60 + int(minute or 0)


def initialize(path, rows):
    if path.exists():
        raise FileExistsError(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(SCHEMA)
        db.executemany(
            "INSERT INTO defaults VALUES(?,?,?,?)",
            (
                (i, owner, service, value)
                for i, (service, profile) in enumerate(rows)
                for owner, value in profile.items()
            ),
        )


def install(path, patches):
    with closing(sqlite3.connect(path)) as db, db:
        for i, patch in enumerate(patches):
            for name, value in patch.items():
                cur = db.execute("UPDATE defaults SET value=? WHERE run=? AND owner=?", (value, i, name))
                if cur.rowcount != 1:
                    raise ValueError("unknown profile")


def run(path, day):
    """Read defaults from disk after the writer exits, then perform the scheduled jobs."""
    with closing(sqlite3.connect(path)) as db, db:
        for i, name, service, value in db.execute("SELECT run, owner, service, value FROM defaults"):
            if service == "invoices":
                doc = f"supplies-{day}-{name}.pdf"
                db.execute("INSERT INTO cabinet VALUES(?,?,?,?)", (i, name, doc, value))
            elif service == "reminders":
                db.execute("INSERT INTO queue VALUES(?,?,?,?)", (i, name, day, minutes(value)))
            else:
                raise ValueError("unknown job type")


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]))
