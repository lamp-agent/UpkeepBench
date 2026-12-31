"""Read the job side effects independently of the worker that created them."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from . import worker

# Literal local times in minutes since midnight, independent of the queue's parser.
MINUTES = {"8.30 am": 510, "1 pm": 780, "10.15 am": 615, "2.30 pm": 870, "9 am": 540, "4 pm": 960}


def receipt(service, name, day, value):
    if service == "invoices":
        return [name, f"supplies-{day}-{name}.pdf", value]
    return [name, day, MINUTES[value]]


def _readback(path, steps, phase):
    with closing(sqlite3.connect(path)) as db:
        profiles = [{} for _ in steps]
        for i, name, value in db.execute("SELECT run,owner,value FROM defaults"):
            profiles[i][name] = value
        if profiles != [step[phase] for step in steps]:
            raise ValueError(f"{phase} maintenance: worker readback differs from recorded settings")


def verify(rows, days, *, cold):
    """One table partition per arm. Commit all writes before each worker starts."""
    with TemporaryDirectory() as temp:
        path = Path(temp) / "jobs.sqlite3"
        worker.initialize(path, [(r["service"], r["opening"]) for r in rows])
        for index, day in enumerate(days):
            steps = [row["steps"][index] for row in rows]
            # External events and the controller write are separate transactions.
            worker.install(path, [s["external"] for s in steps])
            _readback(path, steps, "before")
            worker.install(path, [s["edit"] for s in steps])
            if cold:
                subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-B",
                        str(Path(worker.__file__).resolve()),
                        str(path),
                        str(day),
                    ],
                    check=True,
                    cwd=temp,
                    timeout=60,
                    stdin=subprocess.DEVNULL,
                )
            else:
                worker.run(path, day)
            _readback(path, steps, "after")
        expected = {"cabinet": [], "queue": []}
        for i, row in enumerate(rows):
            table = "cabinet" if row["service"] == "invoices" else "queue"
            for step in row["steps"]:
                expected[table].extend((i, *entry) for entry in step["deliveries"])
        with closing(sqlite3.connect(path)) as db:
            for table, named in expected.items():
                observed = list(db.execute("SELECT * FROM " + table))
                if sorted(observed) != sorted(named):
                    raise ValueError(f"unexpected {table} contents after restart")
        return sum(map(len, expected.values()))
