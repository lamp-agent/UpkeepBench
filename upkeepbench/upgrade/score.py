"""Replay immutable installations, then score outputs on the host."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..lab.session import changed
from .audit import correct
from .protocol import check_records, manifest
from .runtime import execute


def reduce_job(job, policy, record, files, error, replies):
    s = job.scenario
    modified = changed(s.files, files)
    settings_ok = all(canonical(parse(files[k])) == canonical(parse(job.target[k]))
                      for k in ("memory.json", "bindings.json"))
    row = dict(id=job.key, family=s.name, seed=job.seed, upgrade=job.upgrade,
               switch=job.switch, policy=policy, valid=not error, changed=modified,
               settings_ok=settings_ok, example=None, future=None, live=None, rollback=None,
               protected=None, success=False, error=error, checks=[],
               tokens=record["usage"].get("completion_tokens"))
    if error:
        return row
    protected = True
    for label, rows in replies.items():
        checks = job.probes + s.protected
        flags = []
        for probe, result in zip(checks, rows, strict=True):
            ok = correct(result, probe)
            flags.append(ok)
            reason = "" if ok else result.get("error", "wrong output")
            row["checks"].append(dict(env=label, name=probe.name, passed=ok, reason=reason))
            if not ok and not row["error"]:
                row["error"] = f"{label} / {probe.name} / {reason}"
        main = flags[:len(job.probes)]
        if label == "live":
            row["example"] = main[0]
            row["future"] = all(main[1:])
        row[label] = all(main)
        protected = protected and all(flags[len(job.probes):])
    row["protected"] = protected
    if not settings_ok and not row["error"]:
        row["error"] = "saved settings mismatch"
    if not job.switch and not job.upgrade and modified and not row["error"]:
        row["error"] = "unnecessary change"
    row["success"] = bool(row["live"] and (not job.upgrade or row["rollback"])
                          and protected and settings_ok and not row["error"])
    return row


def grade(jobs, policies, cache, workers=4, *, runner=execute, deduplicate=True):
    """Deduplicate only byte-identical inputs within this invocation, never read old results."""
    batches = {}
    plans = []
    for policy, records in policies.items():
        check_records(jobs, records)
        for job, record in zip(jobs, records, strict=True):
            files, error = job.apply(record)
            indexes = {}
            if not error:
                checks = job.probes + job.scenario.protected
                versions = {"live": job.upgrade}
                if job.upgrade:
                    versions["rollback"] = False
                for name, upgrade in versions.items():
                    batch = (job.scenario.name, upgrade, files, [p.request for p in checks])
                    key = hash_value(batch) if deduplicate else len(batches)
                    indexes[name] = key
                    batches[key] = batch
            plans.append((job, policy, record, files, error, indexes))
    with ThreadPoolExecutor(workers) as pool:
        replies = dict(zip(batches, pool.map(lambda b: runner(*b, cache), batches.values()), strict=True))
    rows = [reduce_job(*plan, {env: replies[idx] for env, idx in indexes.items()})
            for *plan, indexes in plans]
    return dict(manifest=hash_value(manifest(jobs)), rows=rows,
                records={label: hash_value(records) for label, records in policies.items()},
                totals=totals(rows))


def totals(rows):
    result = {}
    for policy in sorted({r["policy"] for r in rows}):
        group = [r for r in rows if r["policy"] == policy]
        stable = [r for r in group if not r["upgrade"] and not r["switch"]]
        upgrades = [r for r in group if r["upgrade"]]
        result[policy] = {
            "success": sum(r["success"] for r in group), "n": len(group),
            "invalid": sum(not r["valid"] for r in group),
            "changed_controls": sum(bool(r["changed"]) for r in stable),
            "controls": len(stable),
            "successful_upgrades": sum(r["success"] for r in upgrades),
            "live_upgrades": sum(r["live"] is True for r in upgrades),
            "lost_on_rollback": sum(r["live"] is True and r["rollback"] is False for r in upgrades),
            "upgrades": len(upgrades),
        }
    return result
