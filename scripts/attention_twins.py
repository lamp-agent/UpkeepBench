"""Verify the first eight qualifying worklists in a seeded proposal stream."""
from itertools import product
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from upkeepbench.attention.frontier import solve
from upkeepbench.attention.twins import GRID


def stream():
    rng = Random(13841)
    for trial in range(50000):
        costs = tuple(rng.randint(2, 7) for _ in range(4))
        w = tuple(rng.randint(2, 9) for _ in range(4))
        low = rng.randint(4, 8)
        high = low + rng.randint(1, 3)
        if costs[1] > low:
            continue
        actions = []
        for bit, minutes in product((0, 1), (low, high)):
            gains = ((w[0],), (bit*w[1],), (0, w[2]), (0, w[3]))
            best = solve(costs, gains, minutes)["first"]
            if len(best) != 1:
                break
            actions.append(best[0])
        if len(actions) == 4:
            a, b, c, d = actions
            if (a != b and c != d and a != c and b != d and len(set(actions)) >= 3
                    and any(k.startswith("read") for k in actions)):
                yield trial, (costs, w, low, high)


if __name__ == "__main__":
    proposals = stream()
    for row in GRID:
        index, candidate = next(proposals)
        if row != candidate:
            raise ValueError("not the earliest eligible grid")
        print("Matched proposal", index)
