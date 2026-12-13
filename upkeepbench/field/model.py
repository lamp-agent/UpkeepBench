"""A workflow with two service formats, two authorized profiles and executable outcomes."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Probe:
    name: str
    request: dict
    expected: object


@dataclass(frozen=True)
class Scenario:
    name: str
    task: str
    files: dict[str, str]  # skill.py, memory.json, bindings.json
    fix: str  # repaired skill.py that still reads the original feed
    alternate: dict[str, str]  # complete contents of memory.json and bindings.json
    manual: str  # standing job rules, usual profile, no future changes
    change: str  # relevant release notes and new service rules
    plan: str  # proposed new profile, without dates or approval
    old: list[Probe]  # same user, old wire format, original settings
    upgraded: list[Probe]  # same user, modern format, original settings
    switched: list[Probe]  # same user, modern format, alternate settings
    protected: list[Probe]  # independent routine, same outputs on both installations
