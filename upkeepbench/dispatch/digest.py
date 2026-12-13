"""Daily community event digests from two residents' local noticeboards."""
from __future__ import annotations

from random import Random

from ..continuity.spec import App, Job


_BY_TIME = '''import json
import sys

request = json.load(sys.stdin)
user = request["user"]
with open("memory.json", encoding="utf-8") as f:
    cap = json.load(f)[user]["max_fee"]
with open("bindings.json", encoding="utf-8") as f:
    board = json.load(f)[user]["board"]

events = [e for e in request["boards"][board] if e["fee"] <= cap]
events.sort(key=lambda e: e["start"])
print(json.dumps([e["title"] for e in events[:3]]))
'''

_FREE_FIRST = _BY_TIME.replace('lambda e: e["start"]', 'lambda e: (e["fee"] > 0, e["start"])')


def _job(user, boards, events, feeds, orders):
    # Feed positions and hand-ranked answers both refer to the original event
    # list. A cross-posted event can appear at a different spot on each board.
    cards = [{"title": title, "start": start, "fee": fee} for title, start, fee in events]
    request = {"user": user, "boards": {
        board: [cards[i] for i in feed] for board, feed in zip(boards, feeds, strict=True)
    }}
    outputs = tuple([events[i][0] for i in order] for order in orders)
    return Job(user, request, outputs)


def build(seed: int) -> App:
    rng = Random(f"digest/{seed}")
    users = tuple(rng.sample(["Ida", "Ben", "Rina", "Jules", "Samir", "Hazel"], 2))
    districts = rng.sample(["West End", "Oak Park", "The Quays", "Midtown", "Hilltop", "South Bay"], 4)
    memory, bindings, jobs = {}, {}, []
    for i, user in enumerate(users):
        boards = districts[2 * i:2 * i + 2]
        low = rng.randint(4, 8)
        high = low + rng.randint(4, 7)
        caps = (low, high) if i == 0 else (high, low)
        memory[user] = tuple({"max_fee": cap} for cap in caps)
        bindings[user] = tuple({"board": board} for board in boards)

        # Both boards carry the same two citywide listings.
        jobs.append(_job(user, boards, [
            ("Library open house", "10:00", 0),
            ("Outdoor cinema", "19:30", low),
        ], ((1, 0), (0, 1)), ((0, 1),) * 8))

        # At either cap, prioritizing free events displaces the morning class.
        early = ((0, 1, 2), (4, 1, 2))
        free = ((1, 2, 3), (1, 2, 5))
        jobs.append(_job(user, boards, [
            ("Chess lesson", "09:00", low),
            ("Bird walk", "10:00", 0),
            ("Book swap", "11:00", 0),
            ("Street concert", "13:00", 0),
            ("Folk dance class", "09:30", low - 1),
            ("Park picnic", "13:00", 0),
        ], ((3, 1, 0, 2), (2, 4, 5, 1)), early * 2 + free * 2))

        # All events charge admission. The two 09:00 workshops are posted in
        # opposite orders and fit only at the higher cap. Both caps are inclusive.
        picks = {low: ((3, 4), (3, 5)), high: ((1, 2, 3), (2, 1, 3))}
        jobs.append(_job(user, boards, [
            ("Pottery class", "08:00", high + 1),
            ("Paper making", "09:00", high),
            ("Block printing", "09:00", low + 1),
            ("Model railway show", "10:00", low),
            ("Stitch club", "11:00", low - 1),
            ("Guided history walk", "12:00", low),
        ], ((0, 3, 1, 2, 4), (2, 0, 1, 5, 3)), (picks[caps[0]] + picks[caps[1]]) * 2))

    return App(
        name="digest",
        task=("List up to three event titles for today from the resident's linked community "
              "noticeboard. Include only events at or below their per-event fee limit."),
        users=users,
        skills=(_BY_TIME, _FREE_FIRST),
        rules=(
            "Take the earliest starts first, keeping noticeboard order for equal times.",
            "Put free events first, then paid ones. Within each group take the earliest "
            "starts first, keeping noticeboard order for equal times.",
        ),
        memory=memory,
        bindings=bindings,
        jobs=tuple(jobs),
    )
