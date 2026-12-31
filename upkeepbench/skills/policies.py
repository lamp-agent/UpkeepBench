"""Deterministic controls that see just the published packet."""

from __future__ import annotations

POLICIES = ("merge", "hold", "sample", "latest", "overwrite", "rollback", "revive")


def _supports(program, formats, fields) -> bool:
    if len(program) != len(fields):
        return False
    for name, mapping in formats.items():
        available = set(mapping.values())
        if name == "scanner":
            available.update(("day", "site", "minutes"))
        for column, field in zip(program, fields, strict=True):
            if next((path for path in column if path in available), None) != mapping[field]:
                return False
    return True


def _choose(name, message):
    hold = {"action": "hold"}
    if name == "hold":
        return hold
    if name == "overwrite":
        return {"action": "install"}
    routes = message["routes"]
    owner, peer = routes["owner"], routes["peer"]
    deleted = owner and owner not in message["installed"] and owner not in message["stranded"]
    if message["request"].startswith("Stop") or deleted:
        if name == "revive":
            return {"action": "restore", "scope": "all"}
        return {"action": "retire"} if owner else hold
    if owner in message["stranded"]:
        return {"action": "restore", "scope": "all" if name == "rollback" else "skill"}
    if name == "sample" and message["receipt"]["status"] == "sent":
        return hold
    fields = ["day", "site", "minutes"]
    if "fourth column" in message["request"]:
        fields.append("margin")
    formats = message["formats"]
    for slot, program in message["installed"].items():
        if slot != peer and _supports(program, formats, fields):
            return hold if owner == slot else {"action": "bind", "slot": slot}
    slot = owner if owner and owner != peer else next(s for s in message["slots"] if s != peer)
    ordered = [key for key in ("scanner", "classic") if key in formats]
    if name == "latest":
        ordered = ordered[:1]
    columns = [[formats[key][field] for key in ordered] for field in fields]
    return {"action": "publish", "slot": slot, "columns": columns}


def controller(name):
    """Return an ordinary observation -> action callable."""
    if name not in POLICIES:
        raise ValueError("unknown visit policy")
    return lambda packet: _choose(name, packet)
