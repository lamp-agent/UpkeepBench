"""Fixture identity and reproducible, one-sibling-per-workflow study forms."""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
import re

from .guest import canonical
from .spec import Episode, LAYERS, VARIANTS, PHASES

VERSION = "upkeep-lab-v0.2-dev"
TRANSFER = frozenset({"sql_tariffs", "mail_invitation_updates", "doc_field_letters", "personal_notices"})


def hash_value(item: object) -> str:
    return sha256(canonical(item).encode("utf-8")).hexdigest()


def replay_input(ep: Episode) -> dict:
    return next(c.request for c in ep.checks if c.phase == "replay")


def public(ep: Episode, records: bool = True) -> dict:
    return {
        "task": ep.task, "receipt": ep.symptom, "request": replay_input(ep),
        "files": {k: ep.files[k] for k in sorted(ep.files) if records or k in LAYERS},
    }


def build(seed: int, split: str = "all") -> dict[str, Episode]:
    from .apps import document, mail, personal, sql
    if split not in ("all", "dev", "transfer"):
        raise ValueError("unknown split")
    result = {}
    groups = {}
    for source in (document, mail, personal, sql):
        for ep in source.build(seed):
            if split != "all" and (ep.family in TRANSFER) != (split == "transfer"):
                continue
            if not all(re.fullmatch(r"[a-zA-Z0-9_.-]+", k) and isinstance(v, str)
                       for k, v in ep.files.items()):
                raise ValueError("file names must be flat ASCII")
            if not set(LAYERS) <= set(ep.files) or not set(ep.reference) <= set(LAYERS):
                raise ValueError(f"unexpected workspace for {ep.family}")
            phases = [c.phase for c in ep.checks]
            if (set(phases) != set(PHASES) or phases.count("replay") != 1
                    or phases.count("future") < 2 or len({c.name for c in ep.checks}) != len(ep.checks)):
                raise ValueError("incomplete checks")
            key = hash_value([VERSION, seed, asdict(ep)])[:24]
            if key in result:
                raise ValueError("duplicate id")
            result[key] = ep
            groups.setdefault(ep.family, []).append(ep.variant)
    if not groups or any(sorted(items) != sorted(VARIANTS) for items in groups.values()):
        raise ValueError("incomplete panel")
    return dict(sorted(result.items()))


def forms(panel: dict[str, Episode]) -> list[list[str]]:
    """Use a balanced Latin rotation so each form contains a mix of causes."""
    groups = {}
    for key, case in panel.items():
        groups.setdefault(case.family, {})[case.variant] = key
    variants = sorted(VARIANTS, key=lambda v: hash_value([v, sorted(panel)]))
    out = [[] for _ in variants]
    for offset, name in enumerate(sorted(groups, key=lambda k: hash_value([k, sorted(panel)]))):
        for i in range(len(variants)):
            out[i].append(groups[name][variants[(i + offset) % len(variants)]])
    return [sorted(keys) for keys in out]
