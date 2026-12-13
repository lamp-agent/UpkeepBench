"""Regenerate the pre-model cost grid. This is a challenge slice, not a demand distribution."""
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from upkeepbench.attention.frontier import solve
from upkeepbench.attention.panel import GRID


def select(i):
    rng = Random("attention/grid/717/" + str(i))
    for _ in range(20000):
        costs = tuple(rng.randint(2, 7) for _ in range(4))
        w = tuple(rng.randint(2, 9) for _ in range(4))
        gains = ((w[0],), (w[1] if i % 4 else 0,), (0, w[2]), (0, w[3]))
        low = rng.randint(max(4, max(costs)-2), min(9, sum(costs)//2))
        high = low + rng.randint(1, 3)
        read, book = [solve(costs, gains, m) for m in (low, high)]
        if i % 2:
            read, book = book, read
        k = i // 2 % 2
        if (read["first"] == ["read " + "CD"[k]] and read["adaptive"] - read["blind"] >= 1
                and all(x.startswith("book") for x in book["first"])
                and book["adaptive"] == book["blind"] and book["adaptive"] > 0
                and (i % 2 or low >= max(costs))
                and (i not in (1, 4) or w[2+k] < max(w[2:]))):
            return costs, w, low, high
    raise ValueError("no qualifying pair")


if __name__ == "__main__":
    for i, row in enumerate(GRID):
        if row != select(i):
            raise ValueError(f"grid differs at {i}")
    print("Verified all eight selected pairs without accessing model actions.")
