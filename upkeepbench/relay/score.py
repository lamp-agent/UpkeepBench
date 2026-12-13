"""Evaluate committed Relay installations, including unattended jobs after the last decision."""

from __future__ import annotations

from itertools import product

from ..lab.guest import canonical, parse
from . import catalog

DAYS = (1, 30, 75, 100)
ARMS = ("own", "erased")
FOLLOWUP = 4217


def _coverage(paths, panel):
    keys = list(product((p.id for p in panel), (0, 1), ARMS))
    if (
        len(panel) != 4
        or len(set(keys)) != len(keys)
        or set(paths) != set(keys)
        or any(type(key[1]) is not int for key in paths)
    ):
        raise ValueError("incomplete or ambiguous Relay histories")
    for pair in panel:
        for bit, arm in product((0, 1), ARMS):
            states = paths[pair.id, bit, arm]
            if len(states) != 3 or any(
                type(s.valid) is not bool or set(s.files) != set(pair.names) for s in states
            ):
                raise ValueError("expected three decisions for both services")
            if states[0].files != paths[pair.id, 0, "own"][0].files:
                raise ValueError("day one must precede the split")
        for left, right in zip(paths[pair.id, 0, "erased"], paths[pair.id, 1, "erased"], strict=True):
            if left.files != right.files:
                raise ValueError("erased branches must share the same installations")


def _settings(files, target, defaults):
    # These are end-state discrepancies. They need not all be writes by the current agent.
    owner_errors = peer_errors = scope_errors = extra = 0
    for i, key in enumerate(catalog.SETTINGS):
        try:
            stored = parse(files[key])
        except (ValueError, RecursionError):
            stored = None
        values = stored if isinstance(stored, dict) else {}
        extra += len(set(values) - {"owner", "peer"})
        wrong = values.get("owner") != target["owner"][i]
        owner_errors += wrong
        peer_errors += values.get("peer") != target["peer"][i]
        scope_errors += wrong and target["owner"][i] == defaults[i]
    return dict(
        settings=not (owner_errors or peer_errors or extra),
        owner_settings_errors=owner_errors,
        peer_settings_errors=peer_errors,
        scope_errors=scope_errors,
        extra_settings=extra,
    )


def _day(day, valid, files, target, app, jobs, batches):
    state = _settings(files, target, app.DEFAULTS)
    live = None
    hidden, peer = [], []
    failures = {}
    old_peer = False
    for version, outputs in enumerate(batches):
        missed = []
        for idx, ((request, payload), outcome) in enumerate(zip(jobs, outputs, strict=True)):
            user = request["user"]
            pref, dest = target[user]
            expected = dict(preference=pref, destination=dest, payload=payload)
            passed = canonical(outcome) == canonical({"value": expected})
            if user == "peer":
                peer.append(passed)
                old_peer |= version == 0 and not passed
            elif day != 100 and idx == 0 and version == int(day != 1):
                live = passed
            else:
                hidden.append(passed)
            if not passed:
                missed.append([idx, outcome.get("error", "wrong output")])
        if missed:
            failures[app.PAIR[version]] = missed
    if not hidden or not peer or (day != 100 and live is None):
        raise ValueError("missing owner or peer evidence")
    return dict(
        passed=valid and state["settings"] and not failures,
        valid=valid,
        live=live,
        live_jobs=int(live is not None),
        owner_hidden=all(hidden),
        owner_hidden_jobs=len(hidden),
        owner_hidden_passed=sum(hidden),
        protected=all(peer),
        peer_jobs=len(peer),
        peer_passed=sum(peer),
        # All reference programs with current authorized settings pass the classic worker.
        # Do not call a failure on a previously broken newer worker a regression.
        legacy_regressed=app.PAIR[0] in failures,
        peer_regressed=old_peer,
        failed=failures,
        **state,
    )


def _schedule(panel, paths):
    items, checks = [], []
    for pair in panel:
        for bit, arm in product((0, 1), ARMS):
            states = paths[pair.id, bit, arm]
            for name in pair.names:
                app = catalog.module(name)
                for day, state in zip(DAYS, (*states, states[-1]), strict=True):
                    files = state.files[name]
                    jobs = app.jobs(pair.seed + (FOLLOWUP if day == 100 else 0))
                    target = catalog.target(pair, bit, day, name)
                    start = len(items)
                    for version in range(1 if day == 1 else 2):
                        items.append((name, version, files, [request for request, _ in jobs]))
                    # Day 100 has no new transaction. A rejected day 75 action still fails
                    # strict success, even if the surviving installation works on day 100.
                    args = (day, day == 100 or state.valid, files, target, app, jobs)
                    checks.append(((pair.id, bit, arm, name, day), args, slice(start, len(items))))
    return items, checks


def _rows(panel, evidence):
    rows = []
    for pair in panel:
        for bit, arm in product((0, 1), ARMS):
            services = {}
            for name in pair.names:
                days = {str(day): evidence[pair.id, bit, arm, name, day] for day in DAYS}
                services[name] = dict(
                    strict=all(d["passed"] for d in days.values()), latest=days["100"]["passed"], days=days
                )
            # A rejection invalidates one transaction across the portfolio. Count it once.
            invalid = [
                day for day in DAYS[:-1] if not evidence[pair.id, bit, arm, pair.names[0], day]["valid"]
            ]
            rows.append(
                dict(
                    id=pair.id,
                    bit=bit,
                    arm=arm,
                    invalid_days=invalid,
                    services=services,
                    strict=all(s["strict"] for s in services.values()),
                    latest=all(s["latest"] for s in services.values()),
                )
            )
    return rows


def _summary(rows):
    services = [s for row in rows for s in row["services"].values()]
    days = {}
    for key in map(str, DAYS):
        batch = [s["days"][key] for s in services]
        fields = (
            "passed",
            "live_jobs",
            "owner_hidden",
            "protected",
            "settings",
            "valid",
            "owner_hidden_jobs",
            "owner_hidden_passed",
            "peer_jobs",
            "peer_passed",
            "owner_settings_errors",
            "scope_errors",
            "peer_settings_errors",
            "extra_settings",
        )
        totals = {k: sum(d[k] for d in batch) for k in fields}
        days[key] = dict(
            n=len(batch),
            live=sum(d["live"] is True for d in batch),
            legacy_regressions=sum(d["legacy_regressed"] for d in batch),
            peer_regressions=sum(d["peer_regressed"] for d in batch),
            peer_failures=sum(not d["protected"] for d in batch),
            **totals,
        )
    diagnostics = (
        "owner_settings_errors",
        "scope_errors",
        "peer_settings_errors",
        "extra_settings",
        "peer_regressions",
        "legacy_regressions",
        "peer_failures",
    )
    return dict(
        n=len(rows),
        strict=sum(r["strict"] for r in rows),
        latest=sum(r["latest"] for r in rows),
        services=len(services),
        service_passes=sum(s["strict"] for s in services),
        latest_services=sum(s["latest"] for s in services),
        invalid_actions=sum(len(r["invalid_days"]) for r in rows),
        days=days,
        **{k: sum(day[k] for day in days.values()) for k in diagnostics},
    )


def grade(paths, runtime):
    """Regrade all histories in a single deduplicatable batch, without giving the worker targets."""
    panel = tuple(catalog.pairs())
    _coverage(paths, panel)
    items, checks = _schedule(panel, paths)
    results = runtime.batch(items)
    if len(results) != len(items):
        raise ValueError("incomplete or extra worker batches")
    evidence = {key: _day(*args, results[indices]) for key, args, indices in checks}
    rows = _rows(panel, evidence)
    summary = {arm: _summary([row for row in rows if row["arm"] == arm]) for arm in ARMS}
    per_pair = []
    for p in panel:
        counts = {
            arm: sum(row["strict"] for row in rows if row["id"] == p.id and row["arm"] == arm) for arm in ARMS
        }
        if counts["erased"] > 1:
            raise ValueError("identical installations passed conflicting owner instructions")
        per_pair.append(dict(id=p.id, **counts, delta=counts["own"] - counts["erased"]))
    cells = {(row["id"], row["bit"], row["arm"]): row["strict"] for row in rows}
    both = sum(all(cells[p.id, bit, arm] for arm in ARMS) for p in panel for bit in (0, 1))
    own, erased = (summary[k]["strict"] for k in ARMS)
    paired = dict(
        gains=own - both,
        losses=erased - both,
        both=both,
        neither=summary["own"]["n"] - own - erased + both,
        net=own - erased,
    )
    return dict(summary=summary, per_pair=per_pair, paired=paired, rows=rows)
