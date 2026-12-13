"""Audit the three authored programs against four independent batches per service."""

from itertools import product

from ..lab.guest import canonical
from .catalog import NAMES, files, module

SEEDS = (8251, 9029, 12468, 13246)


def audit(runtime):
    items, targets = [], []
    for name, edition, v in product(NAMES, ("ORIGINAL", "QUICK", "FIX"), (0, 1)):
        m = module(name)
        installed = files(getattr(m, edition), dict(owner=m.DEFAULTS, peer=m.PEER))
        tasks = [job for seed in SEEDS for job in m.jobs(seed)]
        requests = [request for request, _ in tasks]
        items.append((name, v, installed, requests))
        targets.append((name, edition, v, tasks))
    data = {}
    for (name, edition, v, tasks), rows in zip(targets, runtime.batch(items), strict=True):
        m = module(name)
        failed = []
        for i, ((job, expected), row) in enumerate(zip(tasks, rows, strict=True)):
            pref, dest = m.DEFAULTS if job["user"] == "owner" else m.PEER
            want = dict(value=dict(preference=pref, destination=dest, payload=expected))
            if canonical(row) != canonical(want):
                failed.append(i)
        group = data.setdefault(name, {})
        group.setdefault(edition, {})[str(v)] = dict(jobs=len(tasks), failed=failed)
    for name in NAMES:
        m = module(name)
        results = data[name]
        if results["ORIGINAL"]["0"]["failed"] or any(results["FIX"][v]["failed"] for v in ("0", "1")):
            raise ValueError("unexpected reference behavior")
        index = 0
        for seed in SEEDS:
            n = len(m.jobs(seed))
            if index not in results["ORIGINAL"]["1"]["failed"]:
                raise ValueError("no migration effect")
            if index in results["QUICK"]["1"]["failed"]:
                raise ValueError("workaround misses the live job")
            if not any(index < i < index + n for v in ("0", "1") for i in results["QUICK"][v]["failed"]):
                raise ValueError("workaround unexpectedly complete")
            index += n
        for seed in SEEDS[:2]:
            base = {canonical(r) for r, _ in m.jobs(seed)}
            if any(canonical(r) in base for r, _ in m.jobs(seed + 4217)):
                raise ValueError("day 100 request reused")
    return data
