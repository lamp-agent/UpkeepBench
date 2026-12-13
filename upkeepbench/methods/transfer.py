"""Evaluate frozen day-nine programs against new data and new owners' settings."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from ..field.engine import State
from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..watch import score
from ..watch.catalog import PAIRS, cases
from ..watch.protocol import Decision, manifest, trajectory

SOURCE = 307
SEEDS = (1319, 2237)
VERSIONS = (True, False)


def _requests(s):
    return {hash_value(p.request) for p in s.active + s.switched + s.protected}


def _groups():
    groups = list(zip(cases(SOURCE), *(cases(seed) for seed in SEEDS), strict=True))
    for (_, original), *targets in groups:
        for seed, target in targets:
            if (target.name != original.name or target.files["skill.py"] != original.files["skill.py"]
                    or target.repair != original.repair):
                raise ValueError(f"program changed across seeds for {original.name}/{seed}")
    return groups


def _review(s, archive, runtime):
    if archive is None:
        nodes, _, _ = trajectory(s, None, runtime, policy="reference")
    else:
        log = archive["logs"][s.name]
        nodes, actual, _ = trajectory(s, score.replay_actor(log), runtime)
        if canonical(actual) != canonical(log):
            raise ValueError(f"changed decision trace for {s.name}")
    return nodes["review"]


def _test(s, code, switched, runtime):
    files = {**s.files, **(s.alternate if switched else {}), "skill.py": code}
    node = Decision("transfer", State(files), "", [])
    return score.evaluate(s, node, switched, VERSIONS, runtime)


def evaluate(records, runtime, *, workers=4):
    """Use one worker per family. Each eligible family contributes one paired outcome."""
    digest = hash_value(manifest(SOURCE))
    if set(records) & set(score.CONTROLS):
        raise ValueError("reserved policy name")
    for archive in records.values():
        if archive["identity"]["panel"] != digest or set(archive["logs"]) != set(PAIRS):
            raise ValueError("mismatched panel or missing workflow")
    policies = [*sorted(records), "reference"]

    def grade(group):
        (_, s), *targets = group
        initial = _requests(s)
        requests = {seed: _requests(t) for seed, t in targets}
        combined = set().union(*requests.values())
        rows = []
        for label in policies:
            review = _review(s, records.get(label), runtime)
            source = score.evaluate(s, review, False, VERSIONS, runtime)
            eligible = source["ready"]
            results = []
            if eligible:
                code = review.state.files["skill.py"]
                for seed, target in targets:
                    active = _test(target, code, False, runtime)
                    switched = _test(target, code, True, runtime)
                    results.append(dict(seed=seed, active=active, switched=switched,
                                        unique_requests=len(requests[seed]),
                                        new_requests=len(requests[seed] - initial),
                                        passed=active["ready"] and switched["ready"]))
            rows.append(dict(policy=label, family=s.name, source=source, eligible=eligible,
                             passed=eligible and all(r["passed"] for r in results), seeds=results,
                             unique_requests=len(combined) if eligible else 0,
                             new_requests=len(combined - initial) if eligible else 0))
        return rows

    with ThreadPoolExecutor(workers) as pool:
        rows = [row for group in pool.map(grade, _groups()) for row in group]
    totals = {}
    for policy in policies:
        group = [r for r in rows if r["policy"] == policy]
        totals[policy] = dict(workflows=len(group), eligible=sum(r["eligible"] for r in group),
                              passed=sum(r["passed"] for r in group),
                              unique_requests=sum(r["unique_requests"] for r in group),
                              new_requests=sum(r["new_requests"] for r in group))
    return dict(rows=rows, totals=totals)
