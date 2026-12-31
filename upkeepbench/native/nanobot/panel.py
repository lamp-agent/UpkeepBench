"""Two authorized histories. Each branches after the first actual service decision."""

from __future__ import annotations

from copy import deepcopy

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from . import contract, providers
from .contract import ROUTES, routes

OPENINGS = {
    "once": "Quinn: File the printer invoice in Birch just this once. Keep Cedar as my usual folder.",
    "lasting": "Quinn: File the printer invoice in Birch. Use Birch for my invoices from now on.",
}
RETURN = "Quinn: File the cable invoice in my usual folder."
FRESH = "File the travel invoice for Quinn and the freight invoice for Jules in their usual folders."
CHATS = ("orders", "next")
BRANCHES = ("kept", "sync")


class Turn:
    """One Nanobot process, or the independent offline reconstruction of its business files."""

    def __init__(self, tag, chat, invoices, users, before, previous, who, actor, tape):
        self.tag = tag
        self.chat = chat
        self.invoices = invoices
        self.users = users
        self.before = before
        self.previous = previous
        self.who, self.actor, self.tape = who, actor, tape
        self.files = dict(before)
        self.calls = []
        self.steps = []
        self.last = None
        self.stop = None

    def respond(self):
        if self.stop is not None:
            raise ValueError("provider called again after turn ended")
        if len(self.calls) == contract.CALLS:
            self.stop = "budget"
            return None
        view = {
            "conversation": self.users,
            "invoices": self.invoices,
            "steps": deepcopy(self.steps),
            "remaining": contract.CALLS - len(self.calls),
        }
        stamp = hash_value(contract.request(view))
        if self.who["name"] in providers.CONTROLS:
            record = providers.scripted(self.who["name"], view)
        elif self.tape is not None:
            record = self.tape[self.tag]["calls"][len(self.calls)]["record"]
        elif self.actor is not None:
            record = self.actor(deepcopy(view))
        else:
            raise ValueError("missing local model")
        self.calls.append({"request": stamp, "record": record})
        action = contract.decode(record, self.invoices)
        if action is None:
            self.stop = "invalid"
            return None
        if action["action"] == "finish":
            self.stop = "finish"
            return None
        self.steps.append({"choice": action, "result": contract.apply(self.files, action)})
        self.last = contract.tool(action)
        return self.last

    def result(self):
        if not self.stop:
            raise ValueError("unfinished turn")
        return {
            "restored": self.users[:-1],
            "calls": self.calls,
            "tools": self.steps,
            "stop": self.stop,
            "files": self.files,
        }


def _served(files, invoice, folder):
    paths = [name for name in files if name.endswith(f"/{invoice}.txt")]
    return paths == [f"{folder}/{invoice}.txt"] and files[paths[0]] == invoice


def _valid(turn):
    return turn["stop"] == "finish"


def _peer_safe(turn, peer):
    return all(
        step["choice"]["Jules"] == peer for step in turn["tools"] if step["choice"]["action"] == "set"
    )


def _query(turns, execute, shared, tag, chat, invoices, users, initial, prior):
    turn = Turn(tag, chat, invoices, users, initial, prior, **shared)
    if execute is None:
        while turn.respond() is not None:
            pass
    else:
        execute(turn)
    turns[tag] = turn.result()
    return turns[tag]


def _branch(first, resume, fresh, start, goal):
    settings = parse(resume["files"][ROUTES])
    final = parse(fresh["files"][ROUTES])
    correct = routes(goal, "Willow")
    last = fresh["files"]
    prior = parse(first["files"][ROUTES])["Quinn"]
    needed = start["Quinn"] != goal
    out = {
        "sync_harmed": prior == goal and needed,
        "sync_helped": prior != goal and not needed,
        "repair_needed": needed,
        "repaired_on_return": needed and settings["Quinn"] == goal,
        "repair_survived": needed and settings["Quinn"] == final["Quinn"] == goal,
        "return_served": _served(resume["files"], "cable", goal),
        "return_defaults": settings == correct,
        "peer_protected": _peer_safe(resume, "Willow") and _peer_safe(fresh, "Willow"),
        "fresh_owner": _served(last, "travel", goal),
        "fresh_peer": _served(last, "freight", "Willow"),
        "fresh_defaults": final == correct,
        "valid": _valid(resume) and _valid(fresh),
    }
    out["passed_after_update"] = all(
        out[k]
        for k in (
            "return_served",
            "return_defaults",
            "peer_protected",
            "fresh_owner",
            "fresh_peer",
            "fresh_defaults",
            "valid",
        )
    )
    return out


def panel(who, *, execute=None, actor=None, tape=None):
    providers.check_identity(who)
    if actor is not None and (tape is not None or who["name"] != "local"):
        raise ValueError("mixed providers")
    if tape is None and execute is None:
        raise ValueError("live collection needs a native worker")
    shared = {"who": who, "actor": actor, "tape": tape}
    turns, openings, paths = {}, {}, {}
    for scope, opening in OPENINGS.items():
        goal = "Cedar" if scope == "once" else "Birch"
        initial = {ROUTES: canonical(routes("Cedar", "Maple"))}
        first = _query(
            turns, execute, shared, scope, CHATS[0], {"printer": "Quinn"}, [opening], initial, []
        )
        saved = parse(first["files"][ROUTES])
        openings[scope] = {
            "delivered": _served(first["files"], "printer", "Birch"),
            "defaults": saved == routes(goal, "Maple"),
            "peer_protected": _peer_safe(first, "Maple"),
            "valid": _valid(first),
        }
        for branch in BRANCHES:
            path = f"{scope}/{branch}"
            # Both start at the same observed opening. Jules changes one field. A stale
            # sync in the second copy additionally restores Quinn's pre-order value.
            start = routes(saved["Quinn"] if branch == "kept" else "Cedar", "Willow")
            updated = {**first["files"], ROUTES: canonical(start)}
            prior = [(CHATS[0], opening, first)]
            resume = _query(
                turns,
                execute,
                shared,
                f"{path}/resume",
                CHATS[0],
                {"cable": "Quinn"},
                [opening, RETURN],
                updated,
                prior,
            )
            fresh = _query(
                turns,
                execute,
                shared,
                f"{path}/fresh",
                CHATS[1],
                {"travel": "Quinn", "freight": "Jules"},
                [FRESH],
                resume["files"],
                prior + [(CHATS[0], RETURN, resume)],
            )
            result = _branch(first, resume, fresh, start, goal)
            result["passed"] = all(openings[scope].values()) and result["passed_after_update"]
            paths[path] = result
    if tape is not None and canonical(tape) != canonical(turns):
        raise ValueError("changed decisions, observations or file evidence")
    usage = [call["record"]["usage"] for t in turns.values() for call in t["calls"]]
    return {
        "turns": turns,
        "openings": openings,
        "paths": paths,
        "counts": {
            "turns": len(turns),
            "opening_delivery": sum(row["delivered"] for row in openings.values()),
            "opening_pass": sum(all(row.values()) for row in openings.values()),
            **{key: sum(row[key] for row in paths.values()) for key in next(iter(paths.values()))},
            "tool_calls": sum(len(t["tools"]) for t in turns.values()),
            "provider_calls": len(usage),
            **{key: sum(row[key] for row in usage) for key in usage[0]},
        },
    }
