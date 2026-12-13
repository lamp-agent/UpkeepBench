"""Causal controls for library, settings and rollback, independent of model outputs."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from importlib import import_module

from ..lab.guest import canonical
from .runtime import execute
from .wheels import PAIRS


def fixtures(seeds=(42, 109), families=PAIRS):
    for family in families:
        build = import_module("." + family, __package__).build
        for seed in seeds:
            item = build(seed)
            if item.name != family or min(len(item.active), len(item.switched)) < 4 or len(item.protected) < 2:
                raise ValueError(f"incomplete fixture {family}")
            yield seed, item


def correct(result, probe):
    return set(result) == {"value"} and canonical(result["value"]) == canonical(probe.expected)


def arms(s):
    repaired = {**s.files, "skill.py": s.repair}
    for upgraded in (False, True):
        for switch in (False, True):
            settings = s.alternate if switch else {}
            probes = s.switched if switch else s.active
            yield upgraded, switch, "original", {**s.files, **settings}, probes
            yield upgraded, switch, "compatible", {**repaired, **settings}, probes
        for key in ("memory.json", "bindings.json"):
            files = {**repaired, **s.alternate, key: s.files[key]}
            yield upgraded, True, "stale-" + key, files, s.switched


def audit(cache, workers=4, *, runner=None, source=None, **kwargs):
    run = execute if runner is None else runner
    cases = fixtures(**kwargs) if source is None else source
    def verify(job):
        seed, s, upgraded, switch, arm, files, probes = job
        checks = probes + s.protected
        replies = run(s.name, upgraded, files, [p.request for p in checks], cache)
        ok = [correct(r, p) for p, r in zip(checks, replies, strict=True)]
        current, future = ok[0], ok[1:len(probes)]
        if arm == "original" and upgraded:
            valid = not current and not all(future)
        elif arm.startswith("stale-"):
            valid = not all(future)
        else:
            valid = current and all(future)
        # A failed launch or timeout is never evidence of the intended regression.
        valid = (valid and all(ok[len(probes):])
                 and all(r.get("error") in (None, "skill failed") for r in replies))
        row = dict(family=s.name, seed=seed, upgrade=upgraded, switch=switch, arm=arm,
                   checks=len(ok), matched=sum(ok), valid=valid, outcomes=ok,
                   observations=[r.get("error", "match" if good else "wrong output")
                                 for good, r in zip(ok, replies)])
        if not valid:
            row["issues"] = [(p.name, r, p.expected) for p, r, good in zip(checks, replies, ok) if not good]
        return row

    jobs = [(seed, s, *arm) for seed, s in cases for arm in arms(s)]
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(verify, jobs))
