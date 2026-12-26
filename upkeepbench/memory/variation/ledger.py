"""Store only new file observations alongside a sorted index into the earlier study."""

from __future__ import annotations

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from .. import storage
from ..clarify import protocol
from . import trial


def base():
    return parse((protocol.ROOT / "storage.json").read_bytes())


def pack(views, parent):
    available = storage.unpack(parent)
    reused = sorted(views.keys() & available.keys())
    if any(canonical(views[k]) != canonical(available[k]) for k in reused):
        raise ValueError("different file result for an earlier request")
    return {
        "parent": hash_value(parent),
        "reused": reused,
        "new": storage.pack({k: v for k, v in views.items() if k not in available}),
    }


def restore(doc, parent):
    if (
        not isinstance(doc, dict)
        or set(doc) != {"parent", "reused", "new"}
        or doc["parent"] != hash_value(parent)
        or not isinstance(doc["reused"], list)
        or not all(isinstance(v, str) for v in doc["reused"])
        or doc["reused"] != sorted(set(doc["reused"]))
    ):
        raise ValueError("invalid index into prior file evidence")
    available = storage.unpack(parent)
    new = storage.unpack(doc["new"])
    if new.keys() & available.keys() or not set(doc["reused"]) <= available.keys():
        raise ValueError("unexpected shared transaction")
    return storage.pack({**new, **{k: available[k] for k in doc["reused"]}})


def paired():
    return restore(parse((trial.ROOT / "storage.json").read_bytes()), base())
