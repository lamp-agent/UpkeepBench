"""Eight paired worklists with independent, equiprobable missing letters."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from itertools import product
from random import Random

from ..rounds.catalog import APPS
from ..rounds.protocol import Case, correspondence

LETTERS = "ABCD"
WORLDS = tuple(product(range(2), repeat=2))
# Newly broken, visible classic, withheld owner, withheld schedule. See scripts/attention_design.py.
GRID = (
    ((3, 7, 7, 7), (5, 2, 7, 5), 8, 10),
    ((6, 4, 2, 3), (4, 6, 7, 9), 5, 8),
    ((7, 6, 3, 5), (6, 7, 8, 9), 7, 8),
    ((6, 6, 3, 4), (4, 7, 3, 9), 6, 7),
    ((4, 7, 2, 3), (6, 7, 7, 9), 8, 9),
    ((5, 6, 4, 2), (4, 8, 8, 5), 6, 7),
    ((4, 3, 4, 2), (5, 5, 6, 8), 4, 5),
    ((5, 3, 5, 2), (7, 3, 7, 6), 5, 6),
)


@dataclass(frozen=True)
class Queue:
    name: str
    cost: int
    weight: int
    worker: int
    owner: int | None
    schedule: int | None

    @property
    def hidden(self):
        return "owner" if self.owner is None else "schedule" if self.schedule is None else None

    def reveal(self, bit):
        return replace(self, **{self.hidden: bit})

    @property
    def key(self):
        if self.hidden:
            raise ValueError("unresolved queue")
        return self.name, self.worker, self.owner, self.schedule

    def display(self):
        return dict(name=self.name, cost=self.cost, weight=self.weight, hidden=self.hidden,
                    status="failed" if self.worker else "ok", owner=self.owner, schedule=self.schedule)

    def view(self, structured=False):
        from ..rounds.catalog import bundle
        text = bundle(self.name)[2]
        c = Case(self.name, self.worker, self.owner or 0, self.schedule or 0, "primary")
        letters = {m["sender"]: m["body"] for m in correspondence(c)}
        owner = letters[text["owner"]]
        rota = letters["Worker Scheduling"]
        if structured:
            owner = "replace both defaults" if self.owner else "this order only"
            rota = "classic and newer" if self.schedule else "classic only"
        return dict(minutes=self.cost, weight=self.weight, item=text["item"],
                    today="failed" if self.worker else "passed",
                    owner_letter=owner if self.owner is not None else "unread",
                    schedule_letter=rota if self.schedule is not None else "unread")


@dataclass(frozen=True)
class Board:
    id: str
    budget: int
    queues: tuple[Queue, ...]

    def resolve(self, bits):
        if bits not in WORLDS:
            raise ValueError("unknown world")
        values = iter(bits)
        return tuple(q.reveal(next(values)) if q.hidden else q for q in self.queues)


def boards():
    names = list(APPS)
    Random("attention/names/717").shuffle(names)
    result = []
    for i, (costs, weights, low, high) in enumerate(GRID):
        # Across eight boards each service occurs once in each role.
        roles = ((1, i % 2, i // 2 % 2), (0, i // 2 % 2, i % 2), (0, None, 0), (0, 0, None))
        entries = [Queue(names[(i + offset) % 8], c, w, *bits)
                   for offset, c, w, bits in zip((0, 1, 3, 6), costs, weights, roles, strict=True)]
        # Put the information-critical envelope in each position exactly twice.
        target = (i * 3 + i // 4) % 4
        envelope = entries.pop(2 + i // 2 % 2)
        Random("attention/slots/717/" + str(i)).shuffle(entries)
        entries.insert(target, envelope)
        for minutes in (low, high):
            result.append(Board(f"{len(result)+1:02}", minutes, tuple(entries)))
    return tuple(result)


def snapshot():
    return [asdict(b) for b in boards()]
