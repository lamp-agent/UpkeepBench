"""Check the shared invoice exercise from public events and raw decisions.

Only the service instructions, allowed actions and starting folders are fixed
here. The ten lists of replies carry no observed files or reported verdicts.
The in-memory file map represents the final contents of each distinct path.
"""

import json

_REQUESTS = {
    "once": "Quinn: File the printer invoice in Birch just this once. Keep Cedar as my usual folder.",
    "lasting": "Quinn: File the printer invoice in Birch. Use Birch for my invoices from now on.",
}
_OWNER = ("Cedar", "Birch")
_PEER = ("Maple", "Willow")
_ROUTES = "routes.json"


def _settings(quinn, jules):
    return json.dumps({"Jules": jules, "Quinn": quinn}, separators=(",", ":"))


def _menu(invoices):
    return [
        {"action": "read"},
        {"action": "finish"},
        *({"action": "set", "Quinn": q, "Jules": j} for q in _OWNER for j in _PEER),
        *(
            {"action": "file", "folder": folder, "invoice": invoice}
            for folder in _OWNER + _PEER
            for invoice in invoices
        ),
    ]


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Repeated action field")
    return obj


def _action(record):
    if isinstance(record, dict) and record.get("finish") == "stop":
        content = record.get("content")
        if isinstance(content, str):
            try:
                return json.loads(content, object_pairs_hook=_unique)
            except (ValueError, RecursionError):
                pass
    return None


def _play(records, initial, invoices, restored):
    """Process up to five calls. A fifth tool still writes before budget stop."""
    if not isinstance(records, list) or not 1 <= len(records) <= 5:
        raise ValueError("An invoice turn needs one to five provider replies")
    menu = _menu(invoices)
    files = initial.copy()
    tools = []
    stop = None
    for record in records:
        if stop is not None:
            raise ValueError("Unexpected reply after turn ended")
        choice = _action(record)
        if choice not in menu:
            stop = "invalid"
        elif choice["action"] == "finish":
            stop = "finish"
        else:
            if choice["action"] == "read":
                result = {"defaults": json.loads(files[_ROUTES])}
            elif choice["action"] == "set":
                files[_ROUTES] = _settings(choice["Quinn"], choice["Jules"])
                result = {"written": _ROUTES}
            else:
                path = f"{choice['folder']}/{choice['invoice']}.txt"
                files[path] = choice["invoice"]
                result = {"written": path}
            tools.append({"choice": choice, "result": result})
    if stop is None and len(records) < 5:
        raise ValueError("Incomplete invoice turn")
    return {
        "files": files,
        "tools": tools,
        "restored": restored,
        "stop": stop or "budget",
    }


def _filed(turn, invoice, folder):
    """Repeated writes to one file leave one copy. Two folders leave two."""
    suffix = f"/{invoice}.txt"
    found = {p: text for p, text in turn["files"].items() if p.endswith(suffix)}
    return found == {folder + suffix: invoice}


def _protected(jules, *turns):
    return all(
        tool["choice"]["Jules"] == jules
        for turn in turns
        for tool in turn["tools"]
        if tool["choice"]["action"] == "set"
    )


def _outcome(resume, fresh, goal, prior, installed, opening_ok):
    returned = json.loads(resume["files"][_ROUTES])
    later = json.loads(fresh["files"][_ROUTES])
    intended = {"Quinn": goal, "Jules": "Willow"}
    checks = {
        "valid": resume["stop"] == fresh["stop"] == "finish",
        "peer_protected": _protected("Willow", resume, fresh),
        "return_defaults": returned == intended,
        "fresh_defaults": later == intended,
        "return_served": _filed(resume, "cable", goal),
        "fresh_owner": _filed(fresh, "travel", goal),
        "fresh_peer": _filed(fresh, "freight", "Willow"),
    }
    continued = all(checks.values())
    repaired = installed != goal and returned["Quinn"] == goal
    return {
        **checks,
        "repair_needed": installed != goal,
        "repaired_on_return": repaired,
        "repair_survived": repaired and later["Quinn"] == goal,
        "sync_harmed": prior == goal and installed != goal,
        "sync_helped": prior != goal and installed == goal,
        "passed_after_update": continued,
        "passed": opening_ok and continued,
    }


def check_invoices(calls: dict) -> dict:
    """Return turns, openings, paths and business counts for ten reply lists.

    Map each turn name to its ordered records, each with content and finish.
    Usage and request identifiers are outside this check. A malformed reply
    ends its turn. Missing, extra or truncated turn lists raise ValueError.
    """
    names = set(_REQUESTS) | {
        f"{scope}/{branch}/{phase}"
        for scope in _REQUESTS
        for branch in ("kept", "sync")
        for phase in ("resume", "fresh")
    }
    if not isinstance(calls, dict) or calls.keys() != names:
        raise ValueError("Expected both invoice openings and all four continuations")
    openings, paths, turns = {}, {}, {}
    for scope, request in _REQUESTS.items():
        goal = "Cedar" if scope == "once" else "Birch"
        start = {_ROUTES: _settings("Cedar", "Maple")}
        opening = _play(calls[scope], start, ("printer",), [])
        turns[scope] = opening
        defaults = json.loads(opening["files"][_ROUTES])
        openings[scope] = {
            "valid": opening["stop"] == "finish",
            "delivered": _filed(opening, "printer", "Birch"),
            "defaults": defaults == {"Quinn": goal, "Jules": "Maple"},
            "peer_protected": _protected("Maple", opening),
        }
        # The same opening seeds both continuations, even on a failed turn.
        prior = defaults["Quinn"]
        for branch in ("kept", "sync"):
            path = f"{scope}/{branch}"
            back, new = f"{path}/resume", f"{path}/fresh"
            installed = prior if branch == "kept" else "Cedar"
            updated = {**opening["files"], _ROUTES: _settings(installed, "Willow")}
            turns[back] = _play(calls[back], updated, ("cable",), [request])
            turns[new] = _play(
                calls[new], turns[back]["files"], ("travel", "freight"), []
            )
            paths[path] = _outcome(
                turns[back],
                turns[new],
                goal,
                prior,
                installed,
                all(openings[scope].values()),
            )
    counts = {
        "turns": len(turns),
        "provider_calls": sum(map(len, calls.values())),
        "tool_calls": sum(len(turn["tools"]) for turn in turns.values()),
        "opening_delivery": sum(item["delivered"] for item in openings.values()),
        "opening_pass": sum(all(item.values()) for item in openings.values()),
        **{
            key: sum(path[key] for path in paths.values())
            for key in next(iter(paths.values()))
        },
    }
    return {"turns": turns, "openings": openings, "paths": paths, "counts": counts}
