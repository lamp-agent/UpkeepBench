"""Materialize every reachable installation and run each user's jobs in cold processes."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from importlib import import_module
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.execute import execute, IMAGE
from ..lab.guest import canonical
from ..upgrade.collect import save
from ..watch.study import read
from .spec import BITS, files, index

APPS = ("trips", "pantry", "calendar_slots", "podcasts", "library", "garden", "lessons", "photos")
SEEDS = (601, 1907, 3761)


def build(name, seed):
    if name not in APPS:
        raise ValueError("unregistered service")
    app = import_module("." + name, __package__).build(seed)
    if app.name != name or len(set(app.users)) != 2 or len(app.jobs) != 6:
        raise ValueError("malformed app")
    for u in app.users:
        jobs = [j for j in app.jobs if j.user == u]
        if len(jobs) != 3 or len({canonical([j.outputs[i] for j in jobs[1:]]) for i in range(8)}) != 8:
            raise ValueError("non-discriminating future probes")
    return app


def blocks():
    for seed in SEEDS:
        for name in APPS:
            app = build(name, seed)
            for start in range(0, len(BITS), 8):
                yield seed, app, start


def inputs(app, start):
    return [(files(app, b), job.request) for b in BITS[start:start + 8] for job in app.jobs]


def identity(seed, app, start):
    return dict(app=app.name, seed=seed, start=start, app_hash=hash_value(asdict(app)),
                image=IMAGE, inputs=hash_value(inputs(app, start)))


def audit(*, workers=4, resume=None, batches=blocks):
    """Only reviewed applications from this package are executable. No participant code."""
    def run(item):
        seed, app, start = item
        source = identity(*item)
        path = None
        if resume:
            path = Path(resume) / (hash_value(source) + ".json")
            if path.exists():
                value = read(path)
                if value["source"] != source:
                    raise ValueError("cache mismatch")
                return value
        rows = execute(inputs(app, start), "docker")
        if any(set(r) != {"value"} for r in rows):
            raise RuntimeError(f"{app.name}/{seed}/{start} " + str(next(r for r in rows if "value" not in r)))
        output = dict(source=source, outputs=[r["value"] for r in rows])
        if path:
            save(path, output)
        return output

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run, batches()))


def verify(data, *, batches=blocks):
    """Verify all cold outputs against independent fixture tables before using the ledger."""
    lookup = {}
    failures = []
    for item, row in zip(batches(), data, strict=True):
        seed, app, start = item
        if (canonical(row["source"]) != canonical(identity(*item))
                or len(row["outputs"]) != 8 * len(app.jobs)):
            raise ValueError("unverifiable installation batch")
        for i, b in enumerate(BITS[start:start + 8]):
            outputs = row["outputs"][i * 6:(i + 1) * 6]
            lookup[seed, app.name, b] = outputs
            for k, (job, result) in enumerate(zip(app.jobs, outputs, strict=True)):
                ix = index(app, b, job.user)
                if canonical(result) != canonical(job.outputs[ix]):
                    failures.append((app.name, seed, k, ix, result, job.outputs[ix]))
    if failures:
        raise ValueError(f"{len(failures)} mismatches: {failures[:3]}")
    return lookup
