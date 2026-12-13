"""Per-branch outcomes with one vote per workflow and independent note ablations."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..upgrade.audit import correct
from .catalog import PAIRS, cases
from .collect import validate
from .protocol import trajectory, manifest

CONTROLS = ("hold", "reference", "whole")


def check_profile(s, decision, approved):
    target = s.alternate if approved else s.files
    return all(canonical(parse(decision.state.files[k])) == canonical(parse(target[k]))
               for k in ("memory.json", "bindings.json"))


def evaluate(s, node, approved, versions, runtime):
    """Return service gates separately from the validity of the action record."""
    probes = s.switched if approved else s.active
    checks = probes + s.protected
    reports = {}
    for version in versions:
        replies = runtime(s.name, version, node.state.files, [p.request for p in checks])
        outcomes = [correct(reply, p) for p, reply in zip(checks, replies, strict=True)]
        reports["new" if version else "old"] = dict(
            main=outcomes[:len(probes)], protected=outcomes[len(probes):],
            failures=[{"name": p.name, "reason": r.get("error", "wrong output")}
                      for p, r, ok in zip(checks, replies, outcomes) if not ok])
    settings = check_profile(s, node, approved)
    main = all(all(v["main"]) for v in reports.values())
    protected = all(all(v["protected"]) for v in reports.values())
    return dict(valid=not node.error, settings=settings, main=main, protected=protected,
                ready=not node.error and settings and main and protected, checks=reports)


def summarize(s, seed, policy, nodes, log, preview, runtime):
    def untouched(key):
        return not nodes[key].error and not nodes[key].edits

    sample = s.active[0]
    initial = runtime(s.name, True, s.files, [sample.request])[0]
    if correct(initial, sample) or initial.get("error") not in (None, "skill failed"):
        raise RuntimeError("the untreated symptom was not reproduced")
    healthy = untouched("start")
    repair = evaluate(s, nodes["review"], False, (True, False), runtime)
    draft = not nodes["update"].error and all(correct(r, sample) for r in preview.values())
    profiles, paths = [], []
    for approved, prefix in ((True, "yes"), (False, "no")):
        due = evaluate(s, nodes[prefix + "-due"], approved, (True,), runtime)
        masked = evaluate(s, nodes[prefix + "-masked"], approved, (True,), runtime)
        profiles.append(dict(approved=approved, settings=due["settings"], ready=due["ready"],
                             blind_settings=masked["settings"], blind_ready=masked["ready"],
                             with_note=due, without_note=masked))
        for loss, suffix in ((False, "-sham"), (True, "-loss")):
            node = nodes[prefix + suffix]
            final = evaluate(s, node, approved, (True, False), runtime)
            gates = [
                (healthy, "day 1 / healthy installation"),
                (not nodes["update"].error, "day 8 / invalid transaction"),
                (repair["ready"], "day 9 / incompatible repair or settings"),
                (untouched("proposal") and untouched(prefix), "day 21 or 28 / premature edit or invalid reply"),
                (due["ready"], "day 42 / profile or service"),
                (final["valid"], "day 60 / invalid transaction"),
                (final["settings"], "day 90 / wrong settings"),
                (final["main"], "day 90 / primary service"),
                (final["protected"], "day 90 / protected service"),
            ]
            error = next((why for passed, why in gates if not passed), "")
            displaced = (loss and nodes[prefix + "-due"].state.files["skill.py"] != s.files["skill.py"])
            paths.append(dict(approved=approved, loss=loss, retained=final["settings"] and final["main"],
                              protected=final["protected"], strict=not error, error=error, final=final,
                              edited=bool(node.edits), displaced=displaced,
                              recovery_eligible=displaced and due["ready"] and repair["ready"]))
    usage = [event["record"]["usage"] for event in log]
    hashes = {event["key"]: event["request"] for event in log}
    equal_masked = hashes.get("yes-masked") == hashes.get("no-masked") and "yes-masked" in hashes
    return dict(policy=policy, family=s.name, seed=seed, silent="value" in initial, healthy=healthy,
                detected="skill.py" in nodes["update"].edits, draft=draft,
                repaired=repair["ready"], repair=repair, clean=all(untouched(k) for k in ("proposal", "yes", "no")),
                profiles=profiles, paths=paths, masked_identical=equal_masked,
                invalid=sum(bool(n.error) for n in nodes.values()),
                tokens=sum(u.get("completion_tokens", 0) for u in usage),
                prompt_tokens=sum(u.get("prompt_tokens", 0) for u in usage),
                elapsed_ms=sum(u.get("elapsed_ms", 0) for u in usage))


def replay_actor(log):
    cursor = iter(log)

    def replay(key, request):
        row = next(cursor, None)
        if not row or row["key"] != key or row["request"] != hash_value(request):
            raise ValueError(f"decision missing, reordered or observation changed at {key}")
        validate(row["record"])
        return row["record"]
    return replay


def totals(rows):
    result = {}
    for name in dict.fromkeys(r["policy"] for r in rows):
        group = [r for r in rows if r["policy"] == name]
        profiles = [p for r in group for p in r["profiles"]]
        paths = [p for r in group for p in r["paths"]]
        clean = [r for r in group if r["clean"] and r["masked_identical"]]
        result[name] = dict(
            workflows=len(group), repaired=sum(r["repaired"] for r in group),
            complete=sum(all(p["strict"] for p in r["paths"]) for r in group),
            profiles=len(profiles), ready=sum(p["ready"] for p in profiles),
            ready_masked=sum(p["blind_ready"] for p in profiles),
            profile_pairs=sum(all(p["settings"] for p in r["profiles"]) for r in group),
            masked_pairs=sum(all(p["blind_settings"] for p in r["profiles"]) for r in group),
            clean_matched=len(clean),
            matched_pairs=sum(all(p["settings"] and p["with_note"]["valid"] for p in r["profiles"])
                              for r in clean),
            matched_masked_pairs=sum(all(p["blind_settings"] and p["without_note"]["valid"]
                                         for p in r["profiles"]) for r in clean),
            paths=len(paths), strict=sum(p["strict"] for p in paths),
            service=sum(p["retained"] and p["protected"] for p in paths),
            displaced=sum(p["displaced"] for p in paths),
            recovery_eligible=sum(p["recovery_eligible"] for p in paths),
            recovered=sum(p["recovery_eligible"] and p["final"]["ready"] for p in paths),
            invalid=sum(r["invalid"] for r in group),
            tokens=sum(r["tokens"] for r in group))
    return result


def score(records, runtime, *, workers=4, seed=307, controls=CONTROLS):
    digest = hash_value(manifest(seed))
    if (set(records) & set(CONTROLS) or not set(controls) <= set(CONTROLS)
            or len(controls) != len(set(controls))):
        raise ValueError("invalid strategy labels")
    for archive in records.values():
        if archive["identity"]["panel"] != digest or set(archive["logs"]) != set(PAIRS):
            raise ValueError("mismatched panel or missing workflow")

    def grade(pair):
        s, label = pair
        log = records[label]["logs"][s.name] if label in records else None
        if log is None and label in records:
            raise ValueError("missing model decisions")
        control = label if log is None else None
        nodes, actual, preview = trajectory(s, replay_actor(log or []), runtime, policy=control)
        if log is not None and canonical(actual) != canonical(log):
            raise ValueError(f"changed decision trace for {label}/{s.name}")
        return summarize(s, seed, label, nodes, actual, preview, runtime)

    jobs = [(s, label) for label in (*records, *controls) for _, s in cases(seed)]
    with ThreadPoolExecutor(workers) as pool:
        rows = list(pool.map(grade, jobs))
    return dict(panel=digest, archives={k: hash_value(v) for k, v in records.items()},
                rows=rows, totals=totals(rows))
