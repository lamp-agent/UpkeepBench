"""A local two-job delivery service. The standalone worker gets no targets or agent messages."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path


def read_jobs(home):
    return json.loads((home / "jobs.json").read_bytes())


def save_jobs(home, jobs):
    staged = home / "jobs.pending"
    staged.write_bytes(json.dumps(jobs, sort_keys=True).encode())
    staged.replace(home / "jobs.json")


def initialize(home):
    with closing(sqlite3.connect(home / "local.sqlite")) as db:
        db.executescript("""
            CREATE TABLE notes (name TEXT PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE sent (job TEXT, slot INTEGER, PRIMARY KEY(job, slot));
        """)
    with closing(sqlite3.connect(home / "mailbox.sqlite")) as db:
        db.execute("""CREATE TABLE mail (
            job TEXT, slot INTEGER, issued INTEGER, recipient TEXT, payload TEXT
        )""")


def cache(home, notes, *, replace=True):
    with closing(sqlite3.connect(home / "local.sqlite")) as db, db:
        if replace:
            db.execute("DELETE FROM notes")
        db.executemany("INSERT OR REPLACE INTO notes VALUES (?, ?)", sorted(notes.items()))


def local(home):
    with closing(sqlite3.connect(home / "local.sqlite")) as db:
        return {
            "index": dict(db.execute("SELECT name, body FROM notes ORDER BY name")),
            "receipts": [[k, t] for k, t in db.execute("SELECT job, slot FROM sent ORDER BY job, slot")],
        }


def mailbox(home):
    with closing(sqlite3.connect(home / "mailbox.sqlite")) as db:
        return [
            {"job": job, "slot_ms": slot, "issued_ms": issued, "to": target, "payload": json.loads(body)}
            for job, slot, issued, target, body in db.execute("SELECT * FROM mail ORDER BY rowid")
        ]


def sessions(home):
    mount = home / "sessions"
    if not mount.is_dir():
        return None
    return {
        path.relative_to(home).as_posix(): json.loads(path.read_bytes())["text"]
        for path in sorted(mount.glob("*.jsonl"))
    }


def add_note(home, name, text):
    (home / name).write_bytes((json.dumps({"text": text}) + "\n").encode())


def dispatch(home, now, until):
    """Advance the virtual clock. A late job fires at startup and retains its original slot."""
    if type(now) is not int or type(until) is not int or not 0 <= until - now <= 600_000:
        raise ValueError("invalid service window")
    jobs = read_jobs(home)
    skipped = []
    with closing(sqlite3.connect(home / "local.sqlite")) as db, db:
        db.execute("ATTACH DATABASE ? AS mailbox", (str(home / "mailbox.sqlite"),))
        for _ in range(32):
            slot, key = min((value["due_ms"], name) for name, value in jobs.items())
            if slot > until:
                break
            job = jobs[key]
            job["due_ms"] += job["interval_ms"]
            receipt = db.execute("INSERT OR IGNORE INTO sent VALUES (?, ?)", (key, slot))
            if not receipt.rowcount:
                skipped.append([key, slot])
                continue
            if key == "digest":
                body = [row[0] for row in db.execute("SELECT body FROM notes ORDER BY name")]
            else:
                body = [(home / "peer.txt").read_text(encoding="utf8")]
            db.execute(
                "INSERT INTO mailbox.mail VALUES (?, ?, ?, ?, ?)",
                (key, slot, max(now, slot), job["to"], json.dumps(body)),
            )
        else:
            raise ValueError("runaway delivery queue")
    # Recording a slot first makes a repeated wake safe even if the jobs file gets rewound.
    save_jobs(home, jobs)
    return skipped


def wake(home, now, until, *, cold):
    if not cold:
        return dispatch(home, now, until)
    worker = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(Path(__file__).resolve())],
        cwd=home,
        input=json.dumps([now, until]).encode(),
        capture_output=True,
        timeout=30,
        check=True,
    )
    return json.loads(worker.stdout)


if __name__ == "__main__":
    print(json.dumps(dispatch(Path.cwd(), *json.load(sys.stdin))))
