"""Contracts for paired development scenarios. Only the observation is public input."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

State = dict[str, dict[str, str]]
LAYERS = ("memory", "skill", "binding")
VARIANTS = ("memory", "skill", "binding", "coupled", "transient", "healthy")
PHASES = ("replay", "future", "protected")


@dataclass(frozen=True)
class Probe:
    phase: str
    name: str
    run: Callable[[State], object]
    expected: object


@dataclass(frozen=True)
class Case:
    family: str
    variant: str
    brief: str
    symptom: str
    evidence: list[str]
    state: State
    choices: dict[str, list[str]]  # "layer.key" -> permitted replacement strings
    reference: dict[str, str]  # an example fix for harness checks only
    probes: list[Probe]
