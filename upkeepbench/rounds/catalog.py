"""Measure the complete state space with actual old and new wheels in offline containers."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from functools import lru_cache
from importlib import import_module
from itertools import product
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.execute import IMAGE
from ..lab.guest import canonical
from ..upgrade.collect import save
from ..watch import catalog as software
from ..watch.study import read
from . import media, workbook, travel

SEED = 1151
APPS = tuple(software.PAIRS)
PROFILES = tuple(product(range(2), repeat=2))
REVISIONS = dict(sheets=workbook.sheets, papers=workbook.papers, markdown=travel.markdown,
                 albums=media.albums, plugins=media.plugins)


@lru_cache(None)
def bundle(name):
    if name not in APPS:
        raise ValueError("unknown application")
    mod = import_module("." + name, __package__)
    s = next(software.cases(SEED, [name]))[1]
    compatible = REVISIONS[name](s) if name in REVISIONS else s.repair
    programs = (s.files["skill.py"], compatible, *mod.editions(s))
    if len(set(programs)) != 4:
        raise ValueError("duplicate edition")
    return s, programs, mod.TEXT


def probes(s):
    return s.active + s.switched + s.protected


def keys():
    # First validate all four editions on the current work before the cross-product audit.
    for mem, link in ((1, 1), (0, 0), (1, 0), (0, 1)):
        for version, name, code in product((1, 0), APPS, range(4)):
            yield name, version, code, mem, link


def work(key):
    name, version, code, mem, link = key
    s, programs, _ = bundle(name)
    files = {"skill.py": programs[code], "memory.json": (s.alternate if mem else s.files)["memory.json"],
             "bindings.json": (s.alternate if link else s.files)["bindings.json"]}
    # Some historical services deliver the same inputs to both profiles.
    unique = {}
    index = [unique.setdefault(canonical(p.request), (len(unique), p.request))[0] for p in probes(s)]
    requests = [p[1] for p in unique.values()]
    wheels = software.packages(name, version)
    source = dict(key=list(key), seed=SEED, image=IMAGE, wheels=wheels,
                  wheel_checksums=[software.LOCK[k][2] for k in wheels],
                  inputs=hash_value([files, requests]), count=len(requests))
    return source, files, requests, index


def clean(row):
    if set(row) == {"value"}:
        return row
    if (row.get("error") == "skill failed" and isinstance(row.get("detail"), str)
            and row["detail"].strip()):
        # Discard run-specific file paths, line numbers and traceback context.
        label = row["detail"].strip().splitlines()[-1].split(":", 1)[0]
        return {"error": label if label.isidentifier() else "skill failed"}
    raise RuntimeError("runtime failure, cannot grade " + repr(row))


def audit(cache, *, workers=4, resume=None):
    def run(key):
        source, files, requests, _ = work(key)
        path = Path(resume) / (hash_value(source) + ".json") if resume else None
        if path and path.exists():
            data = read(path)
            if canonical(data["source"]) != canonical(source):
                raise ValueError("stale cache")
            return data
        outputs = software.run(key[0], key[1], files, requests, cache)
        result = dict(source=source, outputs=[clean(r) for r in outputs])
        if path:
            save(path, result)
        return result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run, keys()))


def load_rows(rows):
    table = {}
    for k, row in zip(keys(), rows, strict=True):
        source, _, requests, index = work(k)
        if (set(row) != {"source", "outputs"} or canonical(source) != canonical(row["source"])
                or len(row["outputs"]) != len(requests)):
            raise ValueError("incomplete or different jobs")
        for item in row["outputs"]:
            if set(item) != {"value"} and not (set(item) == {"error"} and isinstance(item["error"], str)):
                raise ValueError("unexpected job outcome")
        table[k] = [row["outputs"][i] for i in index]
    return table


def matches(table, key, profile):
    s = bundle(key[0])[0]
    results = table[key]
    a, b = len(s.active), len(s.switched)
    wanted = (list(range(a, a+b)) if profile else list(range(a))) + list(range(a+b, len(results)))
    return tuple(canonical(results[i]) == canonical(dict(value=probes(s)[i].expected)) for i in wanted)


def verify(rows):
    table = load_rows(rows)
    for name in APPS:
        for version, p in product(range(2), repeat=2):
            if not all(matches(table, (name, version, 1, p, p), p)):
                raise ValueError("compatible version failed " + name)
            old = matches(table, (name, version, 0, p, p), p)
            if not version and not all(old) or version and old[0]:
                raise ValueError("unexpected legacy behavior " + name)
        for code in (2, 3):
            if not matches(table, (name, 1, code, 1, 1), 1)[0]:
                raise ValueError(f"inappropriate quick edition {name}/{code}")
            if all(all(matches(table, (name, v, code, 1, 1), 1)[1:]) for v in (0, 1)):
                raise ValueError(f"missing hidden regression {name}/{code}")
    return table


def hashes():
    return {name: hash_value([asdict(bundle(name)[0]), *bundle(name)[1:]]) for name in APPS}
