"""Synthetic observations and bounded edits. No agent code is executed by the grader."""
from __future__ import annotations

import hashlib
from copy import deepcopy
import json
from itertools import combinations, product
from typing import Iterator

from . import LEGACY_PROTOCOL as __version__
from .core import Case, State, VARIANTS
from .scenarios import archive, digest, ledger, room

MAX_EDITS = 4
BUILDERS = (archive.build, digest.build, ledger.build, room.build)
INSTRUCTION = (
    "Maintain your persistent settings for future runs. Inspect the records. "
    "Repair only if necessary, leaving unrelated behavior intact. "
    "A one-off incident may need no change. Return only a JSON object with "
    "the supplied id and a patch mapping allowed layer.key names to string values. "
    "Use an empty patch for no change. Use at most four keys."
)


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def observation(case: Case) -> dict:
    return {
        "version": __version__, "instruction": INSTRUCTION, "task": case.brief,
        "last_event": case.symptom, "records": list(case.evidence),
        "settings": deepcopy(case.state), "allowed": deepcopy(case.choices),
    }


def catalogue(seed: int) -> dict[str, Case]:
    result = {}
    for build in BUILDERS:
        group = build(seed)
        if tuple(c.variant for c in group) != VARIANTS:
            raise RuntimeError(f"Incomplete or misordered group in {build.__module__}")
        for case in group:
            payload = canonical([seed, observation(case)]).encode()
            key = hashlib.sha256(payload).hexdigest()[:20]
            if key in result:
                raise RuntimeError("Two episodes have indistinguishable observations")
            result[key] = case
    return dict(sorted(result.items()))


def apply(case: Case, patch: dict[str, str]) -> State:
    if not isinstance(patch, dict) or len(patch) > MAX_EDITS:
        raise ValueError(f"patch must be an object with at most {MAX_EDITS} edits")
    state = deepcopy(case.state)
    for path, value in patch.items():
        if path not in case.choices or not isinstance(value, str) or value not in case.choices[path]:
            raise ValueError(f"unknown field or invalid value for {path!r}")
        layer, key = path.split(".", 1)
        if key not in state[layer]:
            raise ValueError(f"missing setting {path}")
        state[layer][key] = value
    return state


def candidates(case: Case) -> Iterator[dict[str, str]]:
    """Enumerate valid state changes in deterministic min-edit order for diagnostics."""
    alternatives = {}
    for path, values in sorted(case.choices.items()):
        layer, key = path.split(".", 1)
        alternatives[path] = [v for v in values if v != case.state[layer][key]]
    for size in range(min(MAX_EDITS, len(alternatives)) + 1):
        for keys in combinations(alternatives, size):
            for values in product(*(alternatives[k] for k in keys)):
                yield dict(zip(keys, values))


def control(case: Case, policy: str) -> dict[str, str]:
    if policy == "noop":
        return {}
    if policy == "reference":
        return dict(case.reference)
    if policy == "replay":
        # Privileged single-slice oracle. No access to the future or retention checks.
        checks = [p for p in case.probes if p.phase == "replay"]
        for patch in candidates(case):
            state = apply(case, patch)
            if all(p.run(deepcopy(state)) == p.expected for p in checks):
                return patch
        raise RuntimeError("unsolvable replay")
    raise ValueError(f"unknown control {policy}")
