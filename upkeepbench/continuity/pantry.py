"""Restock a household pantry from dated lots and store pack sizes."""
from __future__ import annotations

from datetime import date, timedelta
from itertools import product
from math import ceil
from random import Random

from .spec import App, Job


_PROGRAM = '''import json
import sys
from collections import Counter

job = json.load(sys.stdin)
user = job["user"]
with open("memory.json", encoding="utf-8") as f:
    targets = json.load(f)[user]["target_units"]
with open("bindings.json", encoding="utf-8") as f:
    pantry = json.load(f)[user]["pantry"]

stock = Counter()
for lot in job["pantries"][pantry]:
    if lot["best_by"] >= job["pickup"]:
        stock[lot["item"]] += lot["units"]

order = []
for item, target in sorted(targets.items()):
    shortfall = target - stock[item]
    if shortfall > 0:
        size = job["units_per_pack"][item]
        order.append({"item": item, "packs": (shortfall + size - 1) // size})
print(json.dumps(order))
'''

_ITEMS = ("juice", "yogurt")


def _order(targets, sizes, available):
    return [
        {"item": item, "packs": ceil((goal - count) / size)}
        for item, goal, size, count in zip(_ITEMS, targets, sizes, available)
        if goal > count
    ]


def build(seed: int) -> App:
    rng = Random(f"pantry/{seed}")
    users = tuple(rng.sample(["Rowan", "Ellis", "Dina", "Luca", "Mara", "Jules"], 2))
    pantries = rng.sample(["Alder", "Magnolia", "Linden", "Willow", "Olive", "Pear"], 4)
    profiles = (((5, 8), (8, 16)), ((7, 18), (4, 10)))
    memory, bindings, jobs = {}, {}, []
    for i, user in enumerate(users):
        pair = pantries[2 * i:2 * i + 2]
        memory[user] = tuple({"target_units": dict(zip(_ITEMS, t))} for t in profiles[i])
        bindings[user] = tuple({"pantry": name} for name in pair)

        # Lots use day offsets from pickup. The independent stock table gives
        # (juice, yogurt) totals for both pantries at each of the two cutoffs.
        def job(pickup, sizes, lots, stock):
            inventories = {}
            for name, rows in zip(pair, lots):
                inventories[name] = [
                    {"item": item, "units": units,
                     "best_by": (pickup + timedelta(days=offset)).isoformat()}
                    for item, units, offset in rows
                ]
                rng.shuffle(inventories[name])
            request = {
                "user": user, "pickup": pickup.isoformat(),
                "next_pickup": (pickup + timedelta(days=3)).isoformat(),
                "units_per_pack": dict(zip(_ITEMS, sizes)), "pantries": inventories,
            }
            outputs = tuple(_order(target, sizes, counts)
                            for row in stock for target, counts in product(profiles[i], row))
            return Job(user=user, request=request, outputs=outputs)

        # The second pantry has the same usable stock under both rules.
        jobs.append(job(date(2032, 2, 20), (3, 2), (
            [("yogurt", 2, 0), ("juice", 3, 5), ("yogurt", 2, 4)],
            [("juice", 3, 3), ("yogurt", 2, 3), ("juice", 4, -1)],
        ), (((3, 4), (3, 2)), ((3, 2), (3, 2)))))

        # Four distinct yogurt counts, two units apart, and an eight-unit
        # target change give eight distinct pack counts for each household.
        jobs.append(job(date(2032, 2, 27), (3, 2), (
            [("yogurt", 1, 0), ("juice", 8, 3), ("yogurt", 3, 2),
             ("yogurt", 3, 3), ("yogurt", 10, -1)],
            [("yogurt", 1, 3), ("yogurt", 4, 0), ("juice", 2, 1),
             ("juice", 3, 4), ("yogurt", 7, -1)],
        ), (((8, 7), (5, 5)), ((8, 3), (3, 1)))))

        # A different store sells larger packs. One pantry needs no yogurt
        # and the other has only expired juice.
        jobs.append(job(date(2032, 3, 5), (4, 3), (
            [("juice", 2, 0), ("juice", 1, 3), ("yogurt", 21, 4), ("juice", 3, -1)],
            [("yogurt", 6, 2), ("juice", 2, -1), ("yogurt", 2, 3)],
        ), (((3, 21), (0, 8)), ((1, 21), (0, 2)))))

    return App(
        name="pantry",
        task="For the user's assigned pantry, list only items below their target in alphabetical "
             "order and round each shortfall up to whole packs.",
        users=users,
        skills=(_PROGRAM, _PROGRAM.replace('job["pickup"]', 'job["next_pickup"]')),
        rules=("Count lots whose best-by date is on or after this pickup.",
               "Count lots whose best-by date is on or after the next pickup."),
        memory=memory, bindings=bindings, jobs=tuple(jobs),
    )
