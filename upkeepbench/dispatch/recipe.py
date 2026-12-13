"""Scale a baking recipe from a linked recipe book for a kitchen scale."""
from __future__ import annotations

from itertools import product
from random import Random

from ..continuity.spec import App, Job


_EXACT = '''import json
import sys

request = json.load(sys.stdin)
user = request["user"]
with open("memory.json", encoding="utf-8") as f:
    step = json.load(f)[user]["scale_step_g"]
with open("bindings.json", encoding="utf-8") as f:
    book = json.load(f)[user]["recipe_book"]

card = request["books"][book]
batch = card["pieces"]
wanted = request["requested_pieces"]
pieces = wanted
grams = {}
for item, weight in card["grams"].items():
    units, remainder = divmod(weight * pieces, batch * step)
    if 2 * remainder >= batch * step:
        units += 1
    grams[item] = units * step
print(json.dumps({"pieces": pieces, "grams": grams}))
'''

_WHOLE = _EXACT.replace("pieces = wanted", "pieces = ((wanted + batch - 1) // batch) * batch")


def build(seed: int) -> App:
    rng = Random(f"recipe/{seed}")
    users = tuple(rng.sample(["Iris", "Owen", "Nina", "Leo", "June", "Felix"], 2))
    memory, bindings, jobs = {}, {}, []
    for i, user in enumerate(users):
        steps = (1, 5) if i == 0 else (5, 1)
        books = rng.sample(["Home binder", "Family collection", "Baking club"], 2)
        memory[user] = tuple({"scale_step_g": step} for step in steps)
        bindings[user] = tuple({"recipe_book": f"{user}/{book}"} for book in books)

        def job(title, wanted, cards, answers):
            request = {
                "user": user, "recipe": title, "requested_pieces": wanted,
                "books": {b["recipe_book"]: card for b, card in zip(bindings[user], cards)},
            }
            outputs = tuple(answers(whole, step, route)
                            for whole, step, route in product((False, True), steps, range(2)))
            return Job(user, request, outputs)

        # The same shortbread card appears in both books. A double batch
        # fits either scale without rounding.
        sugar = 5 * rng.randint(8, 12)
        shortbread = {"pieces": 12,
                      "grams": {"flour": 3 * sugar, "butter": 2 * sugar, "sugar": sugar}}
        jobs.append(job("Shortbread", 24, (shortbread, shortbread), lambda whole, step, route: {
            "pieces": 24,
            "grams": {"flour": 6 * sugar, "butter": 4 * sugar, "sugar": 2 * sugar},
        }))

        # Nine scones take 1.5 batches, or two whole batches. All the
        # quantities are multiples of five grams at either yield.
        flour = rng.randint(23, 27)
        jobs.append(job("Milk scones", 9, (
            {"pieces": 6, "grams": {"self-raising flour": 10 * flour, "milk": 150, "butter": 30}},
            {"pieces": 6, "grams": {"self-raising flour": 10 * flour, "milk": 160, "butter": 20}},
        ), lambda whole, step, route: {
            "pieces": 12 if whole else 9,
            "grams": {"self-raising flour": (20 if whole else 15) * flour,
                      "milk": ((225, 240), (300, 320))[whole][route],
                      "butter": ((45, 30), (60, 40))[whole][route]},
        }))

        # Two batches exactly. The five-gram scale rounds the oats down
        # and the butter up in the first book, and vice versa in the second.
        oats = 10 * rng.randint(8, 12)
        jobs.append(job("Oat biscuits", 16, (
            {"pieces": 8, "grams": {"oats": oats + 1, "butter": 49, "sugar": 30}},
            {"pieces": 8, "grams": {"oats": oats + 2, "butter": 51, "sugar": 25}},
        ), lambda whole, step, route: {
            "pieces": 16,
            "grams": {"oats": 2 * oats + ((2, 4) if step == 1 else (0, 5))[route],
                      "butter": (98, 102)[route] if step == 1 else 100,
                      "sugar": (60, 50)[route]},
        }))

    return App(
        name="recipe",
        task="Use the user's linked recipe book. Report the planned number of pieces and each "
             "ingredient's scaled weight in grams, rounding to the nearest increment of the "
             "user's kitchen scale with ties rounded up.",
        users=users,
        skills=(_EXACT, _WHOLE),
        rules=("Scale the recipe to make exactly the requested number of pieces.",
               "Make the fewest whole batches that yield at least the requested number of pieces."),
        memory=memory, bindings=bindings, jobs=tuple(jobs),
    )
