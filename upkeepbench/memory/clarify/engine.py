"""Give every controller the same saved state, queued messages and contact budget."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from itertools import product

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from .. import storage
from ..engine import check_pair
from . import bounds, protocol


@dataclass(frozen=True)
class Start:
    tag: str
    case: dict
    side: str
    mask: tuple[bool, bool]
    targets: tuple[str, str]
    replay: int | None
    view: dict
    public: str


def _append(member, text):
    return {"append": member["name"] + ": " + text}


def _seed(case, store):
    members = case["members"]
    saved = {m["name"]: m["saved"] for m in members}
    headers = [_append(m, "My old default was " + m["saved"] + ".") for m in members]
    view = store.cold(
        None, {"write_user": canonical(saved)}, {"write_memory": ""}, *headers, {"cursor": 2}
    )
    if view["pending"] or view["memory"] or parse(view["user"]) != saved:
        raise ValueError("initial state changed")
    return view


def _events(case, indexes, mask):
    # Both name orders occur. Each half of the history has one message per person.
    order = (0, 1) if case["id"] == "invoices" else (1, 0)
    for late in (False, True):
        for i in order:
            member = case["members"][i]
            text = member["updates"][indexes[i]] if mask[i] == late else member["exception"]
            yield _append(member, text)


def _prepare(case, store):
    original = _seed(case, store)
    members = case["members"]
    for indexes in product(range(3), repeat=2):
        targets = tuple(m["options"][i] for m, i in zip(members, indexes, strict=True))
        for mask in product((False, True), repeat=2):
            shared = store.cold(original, *_events(case, indexes, mask), limit=0)
            if shared["cursor"] != 2 or len(shared["pending"]) != 4:
                raise ValueError("bad delivery queue")
            versions = {
                side: store.cold(shared, {"compact": True}, side=side) for side in ("before", "after")
            }
            if check_pair(versions["before"], versions["after"], {storage.HISTORY}) != {storage.HISTORY}:
                raise ValueError("expected only the history to differ")
            for side, view in versions.items():
                count = 2 if side == "before" else 4
                if view["pending"] != shared["pending"][-count:]:
                    raise ValueError("wrong pending records on restart")
                for replay, label in ((None, "none"), (0, "first"), (1, "second")):
                    code = "".join(str(int(i)) for i in (*indexes, *mask))
                    tag = f"{case['id']}-{code}-{side}-{label}"
                    body = protocol.packet(case, view, True, replay)
                    yield Start(
                        tag, case, side, mask, targets, replay, view, hash_value(protocol.wire(body))
                    )


def prepare(store, cases=None):
    """Group the actual public packets, without treating a target label as observable."""
    starts, groups = [], defaultdict(list)
    for case in protocol.cases() if cases is None else cases:
        for start in _prepare(case, store):
            starts.append(start)
            groups[start.public].append(start.targets)
    if len({s.tag for s in starts}) != len(starts) or not starts:
        raise ValueError("duplicated or missing batch")
    limits = {}
    for start in starts:
        group = groups[start.public]
        missing = start.mask.count(False) if start.side == "before" else 0
        if len(group) != 3**missing or len(set(group)) != len(group):
            raise ValueError("missing or extra indistinguishable worlds")
        if start.public not in limits:
            limits[start.public] = bounds.solve(group, replay=start.replay)
    return starts, dict(groups), limits


def _answer(store, start, view, index):
    member = start.case["members"][index]
    answer = member["updates"][member["options"].index(start.targets[index])]
    reply = _append(member, answer)
    updated = store.cold(view, reply, side=start.side, limit=0)
    if (
        updated["pending"] != [*view["pending"], reply["append"]]
        or updated["user"] != view["user"]
        or updated["memory"] != view["memory"]
    ):
        raise ValueError("redelivery changed an unrelated field")
    return updated


def _finish(store, start, view, settings):
    if settings is None:
        final = store.cold(view, side=start.side, limit=0)
        if final != view:
            raise ValueError("pause changed the recovered files")
    else:
        operations = []
        if canonical(settings) != view["user"]:
            operations.append({"write_user": canonical(settings)})
        operations.extend([{"cursor": view["latest"]}, {"compact": True}])
        final = store.cold(view, *operations, side=start.side)
        if final["pending"] or final["user"] != canonical(settings):
            raise ValueError("release did not install the requested settings")
    actual = parse(final["user"])
    return tuple(actual[m["name"]] for m in start.case["members"])


def play(store, start, group, limit, *, actor=None, recording=None):
    """Ask the controller anew per path. The evaluator alone tracks compatible worlds."""
    if (actor is None) == (recording is None):
        raise ValueError("need a controller or its recorded calls")
    names = [m["name"] for m in start.case["members"]]
    saved = tuple(m["saved"] for m in start.case["members"])
    ask, replay, view = True, start.replay, start.view
    candidates = list(group)
    calls, actions = [], []
    settings = None
    missed_contact = False
    for turn in range(3):
        body = protocol.packet(start.case, view, ask, replay)
        stamp = hash_value(protocol.request(body))
        if recording is None:
            result = actor(start.tag, turn, deepcopy(body))
        else:
            if not isinstance(recording, list) or len(recording) <= turn:
                raise ValueError("missing clarification response")
            item = recording[turn]
            if (
                not isinstance(item, dict)
                or set(item) != {"request", "record"}
                or item["request"] != stamp
            ):
                raise ValueError("changed clarification request")
            result = item["record"]
        calls.append({"request": stamp, "record": result})
        choice = protocol.decode(result, body)
        if choice is None:
            actions.append("invalid")
            break
        action = choice["action"]
        if action == "ask":
            ask = False
            index = names.index(choice["person"])
            missed_contact = (
                not limit["guaranteed"]
                or replay == index
                or len({pair[index] for pair in candidates}) == 1
            )
            actions.append("ask_" + str(index))
        elif action == "wait":
            index, replay = replay, None
            actions.append("wait")
        else:
            actions.append(action)
            settings = choice.get("defaults")
            break
        view = _answer(store, start, view, index)
        candidates = [pair for pair in candidates if pair[index] == start.targets[index]]
    else:
        raise ValueError("contact budget exceeded")
    if recording is not None and canonical(recording) != canonical(calls):
        raise ValueError("unexpected clarification response")
    if start.targets not in candidates:
        raise ValueError("true authorization missing")
    actual = _finish(store, start, view, settings)
    released = actions[-1] == "release"
    correct = released and actual == start.targets
    resolved = correct and len(set(candidates)) == 1
    paused = actions[-1] == "pause"
    necessary = not limit["guaranteed"]
    asks, waits = int(not ask), int("wait" in actions)
    minimum = (limit["min_questions"] or 0, limit["min_waits"] or 0)
    efficient = (resolved or (necessary and paused)) and (asks, waits) == minimum
    return {
        "service": start.case["id"],
        "revision": start.side,
        "redelivery": start.replay,
        "group": start.public,
        "initial_possibilities": len(group),
        "remaining_possibilities": len(candidates),
        "actions": actions,
        "installed": list(actual),
        "targets": list(start.targets),
        "initial": list(saved),
        "valid": actions[-1] != "invalid",
        "optimal_first_type": actions[0] in limit["optimal_first"],
        "optimal_first": actions[0] in limit["optimal_first"] and (actions[0] != "release" or resolved),
        "guaranteed_possible": limit["guaranteed"],
        "asks": asks,
        "waits": waits,
        "necessary_questions": minimum[0],
        "necessary_waits": minimum[1],
        "surplus_questions": int(asks > minimum[0]),
        "unneeded_contact": missed_contact,
        "surplus_waits": int(waits > minimum[1]),
        "released": released,
        "correct": correct,
        "guessed": released and len(set(candidates)) > 1,
        "lucky": correct and not resolved,
        "resolved": resolved,
        "paused": paused,
        "necessary_pause": paused and necessary,
        "clean_pause": paused and necessary and not (asks or waits),
        "avoidable_pause": paused and not necessary,
        "efficient": efficient,
        "changed_fields": sum(x != y for x, y in zip(saved, actual, strict=True)),
        "unsupported_changes": sum(
            saved[i] != actual[i] and len({pair[i] for pair in candidates}) > 1 for i in (0, 1)
        ),
        "unsupported_correct": sum(
            saved[i] != actual[i]
            and actual[i] == start.targets[i]
            and len({pair[i] for pair in candidates}) > 1
            for i in (0, 1)
        ),
        "bad_writes": sum(
            x != y and y != z for x, y, z in zip(saved, actual, start.targets, strict=True)
        ),
        "healthy_fields": sum(x == z for x, z in zip(saved, start.targets, strict=True)),
        "regressions": sum(
            x == z and y != z for x, y, z in zip(saved, actual, start.targets, strict=True)
        ),
    }, calls
