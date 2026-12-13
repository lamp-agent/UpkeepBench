"""Secondary endpoint following a false positive in a day-90 negative control."""
from __future__ import annotations

from ..lab.guest import canonical
from .grade import evidence_id, probes
from .panel import manifest
from .stats import summarize


def retention(rows):
    """Require both successful post-remount service and the reserved checks."""
    summarize(rows)  # Validate shared prefixes, flags, days and denominators.
    data = []
    for row in rows:
        repair, future = row["windows"][-2:]
        if repair["post"] != future["pre"] or future["post"] != future["pre"]:
            raise ValueError("installation changed before unattended checks")
        if set(repair["probes"]) & set(future["probes"]):
            raise ValueError("future checks have already run")
        good = repair["valid"] and repair["after"]
        data.append((row["rollback"], good, future["after"]))

    def count(group):
        return {"paths": len(group),
                "both": sum(ok and future for _, ok, future in group),
                "future_only": sum(not ok and future for _, ok, future in group),
                "lost": sum(ok and not future for _, ok, future in group),
                "neither": sum(not ok and not future for _, ok, future in group)}
    return {"all": count(data), "rollback": count([r for r in data if r[0]]),
            "sham": count([r for r in data if not r[0]])}


def summarize_evidence(report, panel=None):
    rows = report["rows"]
    if panel is not None:
        if manifest(panel) != report["manifest"]:
            raise ValueError("installed panel digest differs")
        lookup = {s.name: s for s in panel}
        if set(lookup) != {r["family"] for r in rows}:
            raise ValueError("missing or unexpected families")
    if evidence_id(rows) != report["outcomes_sha256"]:
        raise ValueError("outcome digest mismatch")
    if report["summary"] != summarize(rows):
        raise ValueError("inconsistent summaries")
    for r in rows:
        history = r["windows"]
        for w in history:
            if w["switched"] != (r["approved"] and w["day"] >= 35):
                raise ValueError("profile schedule mismatch")
            if panel is not None:
                s = lookup[r["family"]]
                expected = {p.name: p.expected for p in probes(s, w)}
                if w["probes"] != list(expected):
                    raise ValueError("installed checks differ")
                if w["protected"] != all(p.name not in w["failed"] for p in s.protected):
                    raise ValueError("inconsistent protected flag")
            for key, misses in (("pre", "prior_failed"), ("post", "failed")):
                actual = report["evidence"][r["family"]][w[key]]
                for name in w["probes"]:
                    case = actual[name]
                    result = case["observed"]
                    target = canonical(case["expected"])
                    if panel is not None and target != canonical(expected[name]):
                        raise ValueError("installed target differs")
                    if case["pass"] is not ("value" in result and canonical(result["value"]) == target):
                        raise ValueError("output comparison mismatch")
                failures = [p for p in w["probes"] if not actual[p]["pass"]]
                if failures != w[misses] or bool(failures) == w["before" if key == "pre" else "after"]:
                    raise ValueError("inconsistent probe outcomes")
    return {"manifest": report["manifest"], "label": report["label"], "mode": report["mode"],
            "outcomes_sha256": report["outcomes_sha256"], "action_sha256": report["action_sha256"],
            "summary": {key: report["summary"][key] for key in
                        ("primary", "counts", "metrics", "d90_paired")},
            "retention": retention(rows)}
