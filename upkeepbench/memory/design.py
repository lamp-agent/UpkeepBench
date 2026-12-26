"""The development protocol is fixed before collecting the two local pilots."""

from __future__ import annotations

from hashlib import sha256

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from . import controllers, protocol, storage

PILOTS = {
    "granite": {
        "model": "Granite 3.3 2B Instruct Q4_K_M",
        "weights_sha256": "ac71e9e32c0bea919b409c5918f69ca74339854b0319c5065e4e9fb6d95c4852",
    },
    "qwen": {
        "model": "Qwen2.5 Coder 1.5B Instruct Q4_K_M",
        "weights_sha256": "cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046",
    },
}


def manifest():
    _, _, identity = storage.backend()
    cases = protocol.cases()
    return {
        "schema": protocol.SCHEMA,
        "backend": identity,
        "services": cases,
        "scope": list(protocol.SCOPES),
        "forward_options": {
            role: sorted(protocol.forward_services(role)) for role in ("primary", "peer")
        },
        "direction": "Reverse the initial primary value and explicit requests. Keep the menus and peer unchanged.",
        "mirror": "Reverse both lists at the opening only. Discard that branch.",
        "history": {"start": 2, "capacity": 2, "end": 8, "pending_at_return": [3, 4, 5, 6]},
        "second_request": "Cross both peer messages with both compaction revisions.",
        "third_request": {
            "profile": list(protocol.SYNC),
            "note": list(protocol.NOTES),
            "peer": "A new approved value is in force in every arm.",
        },
        "primary": "Count damaged openings once. Require recovery on both peer histories, including owner correctness at return and under both retained-note sync conditions.",
        "companion": [
            "delivery",
            "peer correctness",
            "opening scope pairs",
            "available and read evidence",
            "return success",
            "standing changes lost on return",
            "post-handoff success regardless of opening",
            "erasure pairs with and without a visible note",
            "new peer value lost",
            "erased note contrasts",
            "lookups",
            "writes",
            "token use",
        ],
        "strict": "Opening, return and both retained-note sync arms each serve today and preserve both defaults.",
        "zero_opportunity": "null",
        "policies": list(controllers.POLICIES),
        "local_pilots": PILOTS,
        "guide": protocol.GUIDE,
        "seed": protocol.SEED,
        "sampling": {
            "temperature": 0,
            "context": 8192,
            "concurrency": 1,
            "max_tokens": protocol.TOKEN_LIMIT,
            "response_format": "json_schema",
            "note_characters": protocol.NOTE_LIMIT,
            "calls_per_decision": [1, 2],
            "independent_calls": True,
        },
        "implementation": {
            name: sha256((storage.HERE / (name + ".py")).read_text(encoding="utf8").encode()).hexdigest()
            for name in ("protocol", "engine", "storage", "score", "controllers", "runner")
        },
    }


def checked(root=protocol.ROOT):
    record = parse((root / "design.json").read_bytes())
    if canonical(manifest()) != canonical(record):
        raise ValueError("memory protocol differs from the frozen design")
    return hash_value(record)
