"""Preview duplex sheets and folded booklets for simulated print queues."""
from __future__ import annotations

from itertools import product
from random import Random

from ..continuity.spec import App, Job


_TRAILING = '''import json
import sys

request = json.load(sys.stdin)
user = request["user"]
with open("memory.json", encoding="utf-8") as f:
    binding = json.load(f)[user]["binding"]
with open("bindings.json", encoding="utf-8") as f:
    queue = json.load(f)[user]["queue"]

pages = request["pages"]
sheets = []
if request["layout"] == "duplex":
    for i in range(0, len(pages), 2):
        sheets.append({"front": pages[i:i+1], "back": pages[i+1:i+2] or [None]})
else:
    blanks = [None] * (-len(pages) % 4)
    pages.extend(blanks)
    for i in range(0, len(pages) // 2, 2):
        front = [pages[-i-1], pages[i]]
        back = [pages[i+1], pages[-i-2]]
        if binding == "right":
            front.reverse()
            back.reverse()
        sheets.append({"front": front, "back": back})

if request["queues"][queue] == "face_up":
    sheets.reverse()
print(json.dumps(sheets))
'''

_BACK_COVER = _TRAILING.replace("pages.extend(blanks)", "pages[-1:-1] = blanks")


# Each row describes one physical sheet, front then back, from left to right
# across each face. Numbers refer to positions in the source, zero to a blank.
_DUPLEX = {"left": (((1,), (2,)),), "right": (((1,), (2,)),)}
_EIGHT = {
    "left": (((8, 1), (2, 7)), ((6, 3), (4, 5))),
    "right": (((1, 8), (7, 2)), ((3, 6), (5, 4))),
}
_SIX_TRAILING = {
    "left": (((0, 1), (2, 0)), ((6, 3), (4, 5))),
    "right": (((1, 0), (0, 2)), ((3, 6), (5, 4))),
}
_SIX_COVER = {
    "left": (((6, 1), (2, 0)), ((0, 3), (4, 5))),
    "right": (((1, 6), (0, 2)), ((3, 0), (5, 4))),
}


def build(seed: int) -> App:
    rng = Random(f"printing/{seed}")
    users = tuple(rng.sample(["Inez", "Felix", "Myra", "Hugo", "Lena", "Rami"], 2))
    memory, bindings, jobs = {}, {}, []
    for user in users:
        edges = rng.sample(["left", "right"], 2)
        memory[user] = tuple({"binding": edge} for edge in edges)
        names = rng.sample(["Studio", "Office", "Library", "Workshop"], 2)
        queues = [f"{user}/{name}" for name in names]
        bindings[user] = tuple({"queue": queue} for queue in queues)
        face_up, face_down = rng.sample(queues, 2)

        def job(layout, count, plans):
            start = rng.randint(1, 90)
            pages = list(range(start, start + count))
            request = {"user": user, "layout": layout, "pages": pages,
                       "queues": {face_up: "face_up", face_down: "face_down"}}
            labels = [None, *pages]
            outputs = []
            for plan, edge, queue in product(plans, edges, queues):
                rows = plan[edge]
                outputs.append([
                    {"front": [labels[n] for n in front], "back": [labels[n] for n in back]}
                    for front, back in (rows[::-1] if queue == face_up else rows)
                ])
            return Job(user, request, tuple(outputs))

        jobs.append(job("duplex", 2, (_DUPLEX, _DUPLEX)))
        jobs.append(job("booklet", 8, (_EIGHT, _EIGHT)))
        jobs.append(job("booklet", 6, (_SIX_TRAILING, _SIX_COVER)))

    return App(
        name="printing",
        task=(
            "Preview sheets in submission order. Pair consecutive pages for ordinary duplex. "
            "For folded booklets, nest sheets from outside in with two pages per face. "
            "Mirror both faces for right binding. Show blanks as null. Submit sheets in "
            "reverse order for a face-up queue and in normal order for a face-down queue."
        ),
        users=users,
        skills=(_TRAILING, _BACK_COVER),
        rules=(
            "Pad booklets to a multiple of four by adding any blanks after the final page.",
            "Pad booklets to a multiple of four just before the final page to keep it on the back cover.",
        ),
        memory=memory,
        bindings=bindings,
        jobs=tuple(jobs),
    )
