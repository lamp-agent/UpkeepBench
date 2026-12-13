"""Prepare practice loops from the passages marked in a singer's rehearsal book."""
from __future__ import annotations

from itertools import product
from random import Random

from ..continuity.spec import App, Job


_SKILL = '''import json
import sys

request = json.load(sys.stdin)
user = request["user"]
with open("memory.json", encoding="utf-8") as f:
    lead = json.load(f)[user]["lead_in_bars"]
with open("bindings.json", encoding="utf-8") as f:
    book = json.load(f)[user]["rehearsal_book"]

score = request["books"][book]
loops = sorted([max(1, start - lead), end] for start, end in score["passages"])
@JOIN@
print(json.dumps({"piece": score["piece"], "loops": loops}))
'''

_JOIN = '''merged = []
for start, end in loops:
    if merged and start <= merged[-1][1] + 1:
        merged[-1][1] = max(merged[-1][1], end)
    else:
        merged.append([start, end])
loops = merged'''


def build(seed: int) -> App:
    rng = Random(f"choir/{seed}")
    users = (("Ione", "Heidi", "Brett", "Cleo", "Lars", "Dev")[seed % 6],
             ("Wren", "Ivo", "Lise", "Ali", "Gail")[seed % 5])
    choirs = (("Hilltop Singers", "West End Chorus"), ("River Choir", "Town Hall Ensemble"))
    leads = ((1, 3), (4, 2))
    titles = rng.sample(["Pale Moon", "The Mill", "Heather Road", "A Winter Round",
                         "South Wind", "Orchard Song", "Morning Rain", "Lanterns"], 5)
    memory, bindings, jobs = {}, {}, []
    for i, user in enumerate(users):
        memory[user] = tuple({"lead_in_bars": n} for n in leads[i])
        bindings[user] = tuple({"rehearsal_book": book} for book in choirs[i])

        def job(pieces, passages, answers):
            books = {
                book: {"piece": pieces[k], "passages": [list(pair) for pair in passages[k]]}
                for k, book in enumerate(choirs[i])
            }
            outputs = tuple(
                {"piece": pieces[k], "loops": answers(k, lead, join)}
                for join, lead, k in product((False, True), leads[i], range(2))
            )
            return Job(user, {"user": user, "books": books}, outputs)

        # All choirs open with the same warm-up. Every lead-in reaches bar one.
        jobs.append(job(("Five Note Scale",) * 2, ([(2, 8)],) * 2,
                        lambda *_: [[1, 8]]))

        # Each choir rehearses a different piece before the joint finale.
        # The passages are far enough apart to remain separate at either lead-in.
        entries = (rng.randint(8, 14), rng.randint(18, 25))
        marks = [[(n + 12, n + 16), (n, n + 3)] for n in entries]

        def rehearsal(k, lead, join):
            n = entries[k]
            return [[n - lead, n + 3], [n + 12 - lead, n + 16]]

        jobs.append(job(titles[2 * i:2 * i + 2], marks, rehearsal))

        # Both books contain the same finale in different annotation orders.
        # The inner cue at 11-12 must not shorten the loop ending at 14.
        # Only the shorter lead-in leaves bar 21 unplayed.
        short = min(leads[i])
        cues = [(11, 12), (7 + short, 14), (22 + short, 26), (1, 6), (15 + short, 20)]

        def finale(k, lead, join):
            if join:
                return [[1, 20], [22, 26]] if lead == short else [[1, 26]]
            if lead == short:
                return [[1, 6], [7, 14], [11 - short, 12], [15, 20], [22, 26]]
            return [[1, 6], [5, 14], [9 - short, 12], [13, 20], [20, 26]]

        jobs.append(job((titles[4],) * 2, (cues, cues[::-1]), finale))

    return App(
        name="choir",
        task=(
            "Use the singer's linked rehearsal book. Return the piece and its practice loops "
            "as inclusive bar ranges. Start each marked passage earlier by the singer's lead-in "
            "bars, stopping at bar one. Sort by adjusted start, then end."
        ),
        users=users,
        skills=(_SKILL.replace("@JOIN@", ""), _SKILL.replace("@JOIN@", _JOIN)),
        rules=(
            "Keep a separate loop for every marked passage, even when loops overlap.",
            "After adding lead-ins, merge overlapping loops and loops with no unplayed bar between them.",
        ),
        memory=memory,
        bindings=bindings,
        jobs=tuple(jobs),
    )
