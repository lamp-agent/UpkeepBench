"""A shared revision of skill.py and per-user settings and routing."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from ..lab.guest import canonical


@dataclass(frozen=True)
class Job:
    user: str
    request: dict
    outputs: tuple  # expected outputs indexed by 4*program + 2*preference + route


@dataclass(frozen=True)
class App:
    name: str
    task: str
    users: tuple[str, str]
    skills: tuple[str, str]
    rules: tuple[str, str]
    memory: dict
    bindings: dict
    jobs: tuple[Job, ...]


BITS = tuple(product((0, 1), repeat=5))


def files(app, bits):
    if tuple(bits) not in BITS:
        raise ValueError("expected a five-component installation")
    data = {"skill.py": app.skills[bits[0]]}
    for i, group in enumerate(("memory", "bindings"), start=1):
        options = getattr(app, group)
        data[group + ".json"] = canonical({u: options[u][bits[2 * j + i]]
                                           for j, u in enumerate(app.users)})
    return data


def index(app, bits, user):
    pos = 1 + app.users.index(user) * 2
    return 4 * bits[0] + 2 * bits[pos] + bits[pos + 1]
