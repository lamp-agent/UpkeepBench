"""Build a listening queue from a shared feed and a player's saved positions."""
from __future__ import annotations

import random

from .spec import App, Job


_LOAD = '''import json
import sys

with open("memory.json", encoding="utf-8") as f:
    listeners = json.load(f)
with open("bindings.json", encoding="utf-8") as f:
    players = json.load(f)
request = json.load(sys.stdin)
user = request["user"]
remaining = listeners[user]["minutes"]
positions = request["positions"][players[user]["player"]]
feed = request["episodes"]
'''

_RESUME = '''feed.sort(key=lambda ep: positions.get(ep["id"], 0) == 0)
'''

_PACK = '''queue = []
for episode in feed:
    code = episode["id"]
    start = positions.get(code, 0)
    duration = episode["minutes"] - start
    if 0 < duration <= remaining:
        queue.append({"episode": code, "start_minute": start})
        remaining -= duration
print(json.dumps(queue))
'''


# Each row gives the feed positions to play in the eight installations for
# one listener, with the player changing fastest, then budget, then ordering.
_EXAMPLE = (
    [13, 7, 5, 4, 36],
    [{0: 4, 2: 5}, {0: 4, 2: 5}, {0: 13, 1: 1}, {0: 13, 1: 1}],
    ((0, 1, 3),) * 8,
    ((1, 2, 3),) * 8,
)
_COMMUTE = (
    [12, 11, 10, 15, 14, 6, 5],
    [{1: 11, 3: 6, 4: 7}, {0: 12, 4: 14, 5: 2},
     {1: 11, 3: 6, 4: 6}, {0: 12, 4: 14, 5: 3}],
    ((0, 4), (1, 5, 6), (0, 2, 3), (1, 2, 5, 6),
     (3, 4), (5, 1, 6), (3, 4, 0, 5), (5, 1, 2, 6)),
    ((0, 3), (1, 2), (0, 2, 3), (1, 2, 5, 6),
     (3, 4), (5, 1, 6), (3, 4, 0, 6), (5, 1, 2, 6)),
)
_WALK = (
    [9, 16, 42, 8, 13, 4, 6, 5],
    [{1: 3, 2: 5, 3: 0, 4: 13, 6: 4}, {0: 9, 2: 1, 3: 4, 4: 1, 5: 4},
     {1: 4, 2: 5, 3: 0, 4: 13, 6: 4}, {0: 9, 2: 1, 3: 5, 4: 1, 5: 4}],
    ((0, 3, 6), (1, 3), (0, 1, 3, 5), (1, 3, 4),
     (1, 6, 5), (3, 4), (1, 6, 0, 3), (3, 4, 1)),
    ((0, 1), (1, 3), (0, 1, 3, 5), (1, 3, 4),
     (1, 6, 5), (3, 4, 6), (1, 6, 0, 3), (3, 4, 1)),
)


def build(seed: int) -> App:
    rng = random.Random(seed)
    users = tuple(rng.sample(["Fern", "Eli", "Jo", "Wren", "Maya", "Sam"], 2))
    players = [f"player-{n}" for n in rng.sample(range(100, 1000), 4)]
    budgets = ((20, 35), (21, 34))
    cases = (_EXAMPLE, _COMMUTE, _WALK)
    count = len(users) * sum(len(case[0]) for case in cases)
    codes = iter(rng.sample(range(1000, 10000), count))
    jobs = []
    for listener, user in enumerate(users):
        for lengths, histories, *rows in cases:
            ids = [f"ep-{next(codes)}" for _ in lengths]
            request = {
                "user": user,
                "episodes": [{"id": code, "minutes": n} for code, n in zip(ids, lengths)],
                "positions": {
                    player: {ids[i]: n for i, n in history.items()}
                    for player, history in zip(players, histories)
                },
            }
            outputs = []
            for index, picks in enumerate(rows[listener]):
                history = histories[2 * listener + index % 2]
                outputs.append([{"episode": ids[i], "start_minute": history.get(i, 0)}
                                for i in picks])
            jobs.append(Job(user, request, tuple(outputs)))

    return App(
        name="podcasts",
        task=("Queue podcast episodes that fit the listener's time budget, starting at "
              "the selected player's saved positions."),
        users=users,
        skills=(_LOAD + _PACK, _LOAD + _RESUME + _PACK),
        rules=(
            "Scan the feed in order, skipping finished episodes and any whose remaining "
            "minutes exceed the time left.",
            "Try partly played episodes before new ones, keeping feed order in each group "
            "and skipping any whose remaining minutes exceed the time left.",
        ),
        memory={u: tuple({"minutes": n} for n in pair) for u, pair in zip(users, budgets)},
        bindings={u: ({"player": players[2 * i]}, {"player": players[2 * i + 1]})
                  for i, u in enumerate(users)},
        jobs=tuple(jobs),
    )
