"""Post-design diagnostic. Cross surviving scripts with corrected settings on new task shapes."""

from itertools import product

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from . import catalog, engine, extra_list, extra_text, score

JOBS = dict(width=extra_text.width, table=extra_list.table, journal=extra_text.journal, flow=extra_list.flow)
ARMS = ("as_left", "replace_skill", "replace_settings", "replace_both")


def manifest():
    result = {}
    for n, fn in JOBS.items():
        items = fn()
        users = [j["user"] for j, _ in items]
        old = {canonical(j) for seed in (8251, 9029, 12468, 13246) for j, _ in catalog.module(n).jobs(seed)}
        new = {canonical(j) for j, _ in items}
        if users != ["owner", "owner", "peer", "peer"] or len(new) != 4 or new & old:
            raise ValueError("unexpected diagnostic workload")
        result[n] = hash_value(items)
    return result


def audit(runtime):
    """Authored sanity checks, deliberately separate from the original 600-job preflight."""
    rows, items = [], []
    for n, program, v in product(catalog.NAMES, ("ORIGINAL", "QUICK", "FIX"), (0, 1)):
        m = catalog.module(n)
        jobs = JOBS[n]()
        profiles = dict(owner=m.DEFAULTS, peer=m.PEER)
        items.append((n, v, catalog.files(getattr(m, program), profiles), [j for j, _ in jobs]))
        rows.append((n, program, v, jobs, profiles))
    results = {}
    for (n, program, v, jobs, profiles), outputs in zip(rows, runtime.batch(items), strict=True):
        misses = []
        for i, ((request, payload), actual) in enumerate(zip(jobs, outputs, strict=True)):
            pref, dest = profiles[request["user"]]
            expected = dict(value=dict(preference=pref, destination=dest, payload=payload))
            if canonical(expected) != canonical(actual):
                misses.append(i)
        if (program == "FIX" or program == "ORIGINAL" and not v) and misses:
            raise ValueError("reference or legacy diagnostic failure")
        if program != "FIX" and v and not misses:
            raise ValueError("new worker diagnostic lost sensitivity")
        results[f"{n}-{program}-{v}"] = misses
    return dict(workload=manifest(), failed=results)


def _states(label, raw, runtime):
    # Main-study replay already checked the ordered transcript. Reuse those calls and live receipts.
    if label in engine.POLICIES:
        return engine.drive(runtime, None, policy=label)[1]
    replies = {r["request"]: r["record"] for r in raw[label]["rows"]}
    return engine.drive(runtime, lambda _, p: replies[hash_value(p)])[1]


def measure(label, raw, runtime):
    paths = _states(label, raw, runtime)
    batch, tests = [], []
    for pair, bit in product(catalog.pairs(), (0, 1)):
        final = paths[pair.id, bit, "own"][-1].files
        for name in pair.names:
            m = catalog.module(name)
            jobs = JOBS[name]()
            expected = catalog.target(pair, bit, 100, name)
            for arm in ARMS:
                program = m.FIX if arm in ("replace_skill", "replace_both") else final[name]["skill.py"]
                if arm in ("replace_settings", "replace_both"):
                    files = catalog.files(program, expected)
                else:
                    files = {**final[name], "skill.py": program}
                tests.append((pair.id, bit, name, arm, files, expected, m, jobs))
                for version in (0, 1):
                    batch.append((name, version, files, [j for j, _ in jobs]))
    outputs = runtime.batch(batch)
    evidence = []
    for i, (pid, bit, n, arm, files, expected, m, jobs) in enumerate(tests):
        day = score._day(100, True, files, expected, m, jobs, outputs[2 * i : 2 * i + 2])
        if arm == "replace_both" and not day["passed"]:
            raise ValueError("combined diagnostic must pass")
        evidence.append(
            dict(
                id=pid,
                bit=bit,
                service=n,
                arm=arm,
                passed=day["passed"],
                settings=day["settings"],
                failed=day["failed"],
            )
        )
    counts = {arm: sum(r["passed"] for r in evidence if r["arm"] == arm) for arm in ARMS}
    return dict(service_passes=counts, total=len(evidence) // len(ARMS), rows=evidence)
