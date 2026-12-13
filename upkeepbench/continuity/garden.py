"""Shortlist chores for a balcony or yard herb garden."""
from __future__ import annotations

from itertools import product
from random import Random

from .spec import App, Job


_PROGRAM = '''import json
import sys

request = json.load(sys.stdin)
user = request["user"]
with open("memory.json", encoding="utf-8") as f:
    limit = json.load(f)[user]["minutes_per_chore"]
with open("bindings.json", encoding="utf-8") as f:
    plot = json.load(f)[user]["plot"]

chores = [c for c in request["plots"][plot] if not c["done"] and c["minutes"] <= limit]
chores.sort(key=lambda c: (@ORDER@))
print(json.dumps([c["name"] for c in chores]))
'''


def _job(rng, user, plots, limits, cards, orders):
    request = {"user": user, "plots": {}}
    names = {}
    for plot, herb in plots.items():
        names[plot] = [title.format(herb) for title, *_ in cards]
        rows = [
            {"name": names[plot][i], "minutes": minutes, "due_in_days": due, "done": done}
            for i, (_, minutes, due, done) in enumerate(cards)
        ]
        rng.shuffle(rows)
        request["plots"][plot] = rows

    # Orders refer to the original cards, independent of each plot's display order.
    outputs = tuple(
        [names[plot][i] for i in orders[limit][rule]]
        for rule, limit, plot in product(range(2), limits, plots)
    )
    return Job(user, request, outputs)


def build(seed: int) -> App:
    rng = Random(f"garden/{seed}")
    users = tuple(rng.sample(["Nora", "Graham", "Ellis", "Joan", "Lucy", "Ray"], 2))
    herbs = rng.sample(["sage", "mint", "oregano", "thyme", "chives", "marjoram"], 4)
    sites = (("balcony rail", "window box"), ("patio pots", "raised bed"))
    memory, bindings, jobs = {}, {}, []
    for i, user in enumerate(users):
        plots = dict(zip(sites[i], herbs[2 * i:2 * i + 2]))
        short = rng.choice((8, 10, 12))
        long = short + 10
        limits = (short, long) if i == 0 else (long, short)
        memory[user] = tuple({"minutes_per_chore": n} for n in limits)
        bindings[user] = tuple({"plot": plot} for plot in plots)

        jobs.append(_job(rng, user, plots, limits, [
            ("Water the {}", 4, 0, False),
            ("Trim the {}", short, 1, False),
            ("Label the {}", 2, -1, True),
        ], {n: ((0, 1), (0, 1)) for n in limits}))

        # Both time limits admit these chores. Each rule needs its secondary key.
        jobs.append(_job(rng, user, plots, limits, [
            ("Harvest the {}", 5, 2, False),
            ("Remove dead stems from the {}", short, -1, False),
            ("Check the {} for aphids", 3, 2, False),
            ("Test the soil moisture around the {}", 3, 0, False),
        ], {n: ((1, 3, 2, 0), (3, 2, 0, 1)) for n in limits}))

        # Both limits are inclusive. Feeding takes one minute over the shorter limit.
        jobs.append(_job(rng, user, plots, limits, [
            ("Divide the {}", long, 1, False),
            ("Weed around the {}", short, 1, False),
            ("Feed the {}", short + 1, 0, False),
            ("Transplant the {}", long + 5, -1, False),
            ("Pick yellow leaves off the {}", 2, -2, True),
        ], {short: ((1,), (1,)), long: ((2, 1, 0), (1, 2, 0))}))

    return App(
        name="garden",
        task="Return the names of unfinished chores in my linked garden plot, in priority "
             "order. Include each chore that fits my per-chore time limit.",
        users=users,
        skills=(_PROGRAM.replace("@ORDER@", 'c["due_in_days"], c["minutes"]'),
                _PROGRAM.replace("@ORDER@", 'c["minutes"], c["due_in_days"]')),
        rules=("Sort by earliest due date first, breaking ties by shortest duration.",
               "Sort by shortest duration first, breaking ties by earliest due date."),
        memory=memory, bindings=bindings, jobs=tuple(jobs),
    )
