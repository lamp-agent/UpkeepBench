"""Runnable services shared by the two rounds of each story."""
from __future__ import annotations

from functools import lru_cache
from importlib import import_module

from ..continuity import catalog
from ..continuity.spec import BITS
from ..lab.guest import canonical

SEED = 1907
APPS = catalog.APPS + ("printing", "recipe", "digest", "choir")


@lru_cache(None)
def service(name):
    if name not in APPS:
        raise ValueError("unknown service")
    app = (catalog.build(name, SEED) if name in catalog.APPS
           else import_module("." + name, __package__).build(SEED))
    if app.name != name or len(set(app.users)) != 2 or len(app.jobs) != 6:
        raise ValueError("malformed service")
    for user in app.users:
        jobs = [j for j in app.jobs if j.user == user]
        if (len(jobs) != 3
                or len({canonical([j.outputs[i] for j in jobs[1:]]) for i in range(8)}) != 8):
            raise ValueError("unsupported probes in " + name)
    return app


def blocks():
    for name in APPS:
        for start in range(0, len(BITS), 8):
            yield SEED, service(name), start


def audit(workers=4, resume=None):
    return catalog.audit(workers=workers, resume=resume, batches=blocks)


def verify(rows):
    return {(name, bits): values for (_, name, bits), values in catalog.verify(rows, batches=blocks).items()}
