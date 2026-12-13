"""Public fixture contract. Expected outputs and reference edits stay in the evaluator."""
from __future__ import annotations

from dataclasses import dataclass
import json

LAYERS = ("memory.json", "skill.py", "bindings.json")
VARIANTS = ("memory", "skill", "binding", "coupled", "transient", "healthy")
PHASES = ("replay", "future", "protected", "recurrence")


def text_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"


@dataclass(frozen=True)
class Check:
    phase: str
    name: str
    request: dict
    expected: object


@dataclass(frozen=True)
class Episode:
    family: str
    variant: str
    task: str  # a normal work request or scheduled job, same across siblings
    symptom: str  # first five siblings match, healthy differs
    files: dict[str, str]  # LAYERS plus read-only notes/logs, flat printable UTF-8 text
    reference: dict[str, str]  # replacement TEXT for changed layers only
    checks: list[Check]  # exactly one replay, >=2 future, >=1 protected, >=1 recurrence
