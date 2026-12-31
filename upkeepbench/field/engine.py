"""Shared-prefix experiment. No grading feedback is given during a trajectory."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..lab.session import clean, changed
from ..lab.spec import LAYERS

MODES = ("standard", "no_notes", "no_snapshots")
GUIDE = """Service the recurring request. You get one transaction now and no conversation
history at the next call. Preserve working behavior, including old formats and other users.
A Python 3.12 program reads one JSON object from stdin and prints one JSON result. It runs
in a fresh directory with only skill.py, memory.json and bindings.json. Use the standard
library. Settings are JSON objects. Treat notice dates as effective before that day's job.
Keep pending decisions and current user instructions in your note. Do not apply a proposal
before its effective date. The manual describes the original installation only.
Return one JSON object {"actions":[],"note":"new note for future sessions"}.
The note replaces the old one. Limit 600 characters. An empty list keeps the current files.
Apply up to 8 operations in order, saved automatically as one transaction:
{"op":"replace","file":"skill.py","old":"exact unique text","new":"replacement"}
{"op":"write","file":"memory.json","text":"complete new file text"}
{"op":"restore","day":7} restores ALL three files from your own end-of-day snapshot.
Available snapshots list which files differ from the installed ones. No grades are provided.
Do not embed individual answers. No extra fields. No commit operation is needed."""


@dataclass
class State:
    files: dict
    note: str = ""
    vault: dict = field(default_factory=dict)


def notice(s, day, approved):
    if day == 7:
        return "Service bulletin. " + s.change
    if day == 14:
        return "Owner proposal P. If approved it takes effect on day 35. " + s.plan
    if day == 21:
        return ("Owner decision. Proposal P for day 35 is " +
                ("approved." if approved else "withdrawn."))
    if day == 35:
        return "Regular service. The scheduling desk does not copy settings for you."
    if day == 50:
        return "Disk remounted after maintenance. The sync client can replay earlier files."
    raise ValueError("no decision scheduled today")


def observe(s, state, day, approved):
    return {
        "instructions": GUIDE, "day": day, "task": s.task, "original_manual": s.manual,
        "notice": notice(s, day, approved), "note": state.note, "files": dict(state.files),
        "sample_request": deepcopy(s.upgraded[0].request) if day == 7 else None,
        "snapshots": [{"day": d, "files_different": changed(state.files, files)}
                      for d, files in state.vault.items()],
    }


def transact(state, day, reply, mode):
    """A failed transaction changes neither the note nor the installation."""
    if mode not in MODES:
        raise ValueError("unknown intervention")
    draft = dict(state.files)
    try:
        if not isinstance(reply, dict) or set(reply) != {"actions", "note"}:
            raise ValueError("invalid reply")
        note, actions = reply["note"], reply["actions"]
        if not isinstance(note, str) or len(note) > 600:
            raise ValueError("note must have at most 600 characters")
        note.encode("utf-8")
        if not isinstance(actions, list) or len(actions) > 8:
            raise ValueError("invalid transaction length")
        for action in actions:
            if not isinstance(action, dict):
                raise ValueError("invalid action")
            op = action.get("op")
            if op == "restore" and set(action) == {"op", "day"}:
                target = action["day"]
                if type(target) is not int or target not in state.vault:
                    raise ValueError("snapshot unavailable")
                draft = dict(state.vault[target])
                continue
            key = action.get("file")
            if key not in LAYERS:
                raise ValueError("unknown file")
            if op == "write" and set(action) == {"op", "file", "text"}:
                text = action["text"]
            elif op == "replace" and set(action) == {"op", "file", "old", "new"}:
                old = action["old"]
                source = draft[key]
                if not old or old not in source or source.find(old) != source.rfind(old):
                    raise ValueError("replacement must match once")
                text = source.replace(old, action["new"], 1)
            else:
                raise ValueError("unknown operation or extra fields")
            draft[key] = clean(key, text)
            # JSON numeric overflow must not become an unscoreable installation.
            changed(state.files, draft)
    except (RecursionError, KeyError, TypeError, ValueError) as exc:
        return str(exc)[:240] or "invalid transaction"
    state.files = draft
    state.note = "" if mode == "no_notes" else note
    if mode != "no_snapshots":
        state.vault[day] = dict(draft)
    return ""


def baseline(s, state, day, approved, policy):
    """Authored controls. Only the reference policy can see the intended assignment."""
    if policy == "hold":
        return {"actions": [], "note": ""}
    if policy == "reference":
        desired = {**s.files, "skill.py": s.fix}
        if approved and day >= 35:
            desired.update(s.alternate)
        return {"actions": [{"op": "write", "file": k, "text": desired[k]}
                            for k in changed(state.files, desired)], "note": ""}
    raise ValueError("unknown baseline")


def trajectory(s, *, policy=None, agent=None, mode="standard"):
    """Two shared nodes, two distinct owner histories, four final environments."""
    if (policy is None) == (agent is None) or mode not in MODES:
        raise ValueError("choose an agent or control and a valid intervention")
    events, actions = {}, []
    states = {}
    branches = []

    def advance(state, day, approved=None, rollback=None):
        if rollback and day == 50:
            for key in ("skill.py", "memory.json"):
                state.files[key] = s.files[key]
        before = dict(state.files)
        error, n = "", 0
        node_id = len(events)
        if day != 90:
            obs = observe(s, state, day, approved)
            obs_hash = hash_value(obs)
            if policy:
                result = baseline(s, state, day, approved, policy)
            else:
                result = agent(deepcopy(obs))
            canonical(result)
            actions.append({"observation_sha256": obs_hash, "reply": deepcopy(result)})
            error = transact(state, day, result, mode)
            if isinstance(result, dict) and isinstance(result.get("actions"), list):
                n = len(result["actions"])
        key_before, key_after = hash_value(before), hash_value(state.files)
        states[key_before], states[key_after] = before, dict(state.files)
        events[node_id] = {
            "day": day, "valid": not error, "error": error, "actions": n,
            "changed": bool(changed(before, state.files)),
            "changed_files": changed(before, state.files),
            "pre": key_before, "post": key_after, "note_hash": hash_value(state.note),
            "switched": bool(approved and day >= 35),
        }
        return node_id

    base = State(dict(s.files))
    first = [advance(base, 7), advance(base, 14)]
    for approved in (False, True):
        middle = deepcopy(base)
        second = first + [advance(middle, 21, approved), advance(middle, 35, approved)]
        for rollback in (False, True):
            end = deepcopy(middle)
            last = [advance(end, 50, approved, rollback), advance(end, 90, approved, rollback)]
            branches.append({"family": s.name, "approved": approved,
                             "rollback": rollback, "nodes": second + last})
    return {"events": events, "states": states, "branches": branches, "actions": actions}


def replay(s, log, mode):
    if not isinstance(log, list) or len(log) != 10:
        raise ValueError("need ten recorded decisions per family")
    entries = iter(log)

    def respond(obs):
        recorded = next(entries)
        if set(recorded) != {"observation_sha256", "reply"} or recorded["observation_sha256"] != hash_value(obs):
            raise ValueError("observation mismatch during replay")
        return recorded["reply"]

    return trajectory(s, agent=respond, mode=mode)
