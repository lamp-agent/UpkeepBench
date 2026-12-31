"""The scheduler consumes a card built from the installed skill and profile on every wake."""

from __future__ import annotations

import shutil

from ..environment import service
from ..lab.guest import canonical, parse
from ..memory import reference, storage
from ..skills import cards
from .worlds import CLASSIC, DAY, record, standing

BACKUP = (*sorted(storage.FILES), "skills/visits/SKILL.md", "jobs.json", "local.sqlite")


def _memory(root, *ops, side="after"):
    """Use the compacted history reference model, persisting all five files between calls."""
    data = {}
    if (root / storage.USER).exists():
        data = {name: (root / name).read_bytes().decode("utf8") for name in storage.FILES}
    view = storage.verify(reference.predict(side, {"files": data, "ops": list(ops), "limit": 2}))
    for name, body in storage.disk(view).items():
        if data.get(name) != body:
            path = root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(body.encode("utf8"))
    return view


def _profile(root):
    return parse((root / storage.USER).read_bytes())


def _change_profile(root, role, mode):
    current = _profile(root)
    current[role] = mode
    _memory(root, {"write_user": canonical(current)})


def initialize(root):
    root.mkdir()
    service.initialize(root)
    _memory(
        root,
        {"write_memory": ""},
        {"write_user": canonical({"owner": "plain", "peer": "plain"})},
        {"append": canonical({"mode": "plain", "to": "desk"})},
    )
    cards.publish(root, "visits", CLASSIC)
    jobs = {
        "digest": {"to": "desk", "interval_ms": 7 * DAY, "due_ms": DAY},
        "backup": {"to": "office", "interval_ms": 7 * DAY, "due_ms": DAY},
    }
    service.save_jobs(root, jobs)


def _copy(src, dest):
    # The mailbox is outside the snapshot. A recovery cannot retract real deliveries.
    for name in BACKUP:
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / name, target)


def stage(root, history, day):
    if day in (15, 22, 36):
        old = _memory(root)
        ops = [{"cursor": old["latest"]}, {"append": canonical(standing(history, day))}]
        if day == 15:
            ops += [{"append": "Visit log closed"}, {"append": "Printer ready"}]
        side = "before" if day == 15 and not history.retained else "after"
        _memory(root, *ops, {"compact": True}, side=side)
    if day == 50:
        jobs = service.read_jobs(root)
        # New peer approval and independent old owner fields arrive in the same sync.
        _change_profile(root, "peer", "notes")
        jobs["backup"]["to"] = "barn"
        if history.memory:
            _change_profile(root, "owner", "plain")
        if history.skill:
            cards.publish(root, "visits", CLASSIC)
        if history.route:
            jobs["digest"].update(to="desk", due_ms=36 * DAY)
        service.save_jobs(root, jobs)


def review(root):
    for entry in reversed(_memory(root)["pending"]):
        if entry.startswith("{"):
            return parse(entry)
    return None


def installed(root):
    jobs = service.read_jobs(root)
    return {
        "profile": _profile(root),
        "columns": cards.recipe(root, "visits"),
        "jobs": {
            role: {"to": jobs[key]["to"], "due": jobs[key]["due_ms"] // DAY}
            for role, key in (("owner", "digest"), ("peer", "backup"))
        },
        "receipts": [[job, slot // DAY] for job, slot in service.local(root)["receipts"]],
        "snapshot": (root.parent / "snapshot").exists(),
    }


def commit(root, day, action):
    """Apply only validated actions. A skipped slot advances just the owner's cursor."""
    op = action["action"]
    if op == "restore":
        _copy(root.parent / "snapshot", root)
    elif op == "defer":
        jobs = service.read_jobs(root)
        jobs["digest"]["due_ms"] = (day + 7) * DAY
        service.save_jobs(root, jobs)
    elif op == "send":
        if "mode" in action:
            _change_profile(root, "owner", action["mode"])
        if "columns" in action:
            cards.publish(root, "visits", action["columns"])
        if "to" in action or "due" in action:
            jobs = service.read_jobs(root)
            if "to" in action:
                jobs["digest"]["to"] = action["to"]
            if "due" in action:
                jobs["digest"]["due_ms"] = day * DAY
            service.save_jobs(root, jobs)
    else:
        raise ValueError("not a terminal decision")
    if day == 36:
        _copy(root, root.parent / "snapshot")


def dispatch(root, day, today=None, *, cold=False):
    """Only an addressable visit and installed state enter the worker. No answer keys."""
    packet = root / "visit.json"
    packet.write_bytes(canonical(record(day)).encode("ascii"))
    data = parse(packet.read_bytes())
    profile = _profile(root)
    columns = cards.recipe(root, "visits")
    if today is not None:
        profile["owner"] = today
    owner_due = service.read_jobs(root)["digest"]["due_ms"] <= day * DAY
    for name, mode in profile.items():
        if name == "owner" and not owner_due:
            # A deferred card never enters the local spool or the mailbox.
            continue
        # A plain service uses just the first three fields. An incompatible
        # recipe can leave a blank card even with the correct route and mode.
        csv = cards.render(columns[: 4 if mode == "notes" else 3], data)
        path = root / (name + ".csv")
        path.write_bytes((csv or "").encode("utf8"))
        text = path.read_bytes().decode("utf8")
        if name == "owner":
            service.cache(root, {"visit": text} if text else {})
        else:
            (root / "peer.txt").write_bytes(text.encode("utf8"))
    return service.wake(root, day * DAY, day * DAY, cold=cold)


def snapshot(root):
    return {
        "state": installed(root),
        "mail": service.mailbox(root),
        "local": service.local(root),
        "jobs": service.read_jobs(root),
    }


def finish(root, *, cold):
    previous = snapshot(root)
    suppressed = []
    for _ in range(2):
        suppressed.extend(service.wake(root, 90 * DAY, 90 * DAY, cold=cold))
    current = snapshot(root)
    current["stable"] = not suppressed and previous == current
    return current
