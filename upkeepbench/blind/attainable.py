"""Check aggregate integer grids from the anonymous group-size histogram."""

from __future__ import annotations

from functools import lru_cache
from math import gcd, lcm


def interval(value, denominator, scale):
    """All integer numerators that round to value, excluding odd endpoints at ties."""
    lower = (2 * value - 1) * denominator + value % 2
    upper = (2 * value + 1) * denominator - value % 2
    return max(0, -(-lower // (2 * scale))), upper // (2 * scale)


def _possible(weights, limits, lo, hi, count):
    """Bounded sums of integer case weights, optionally with a fixed number of cases."""
    n = len(weights)
    remaining, units, step = ([0] * (n + 1) for _ in range(3))
    for i in reversed(range(n)):
        remaining[i] = remaining[i + 1] + weights[i] * limits[i]
        units[i] = units[i + 1] + limits[i]
        step[i] = gcd(step[i + 1], weights[i])

    @lru_cache(maxsize=4096)
    def visit(i, low, high, required):
        w = weights[i]
        low, high = max(low, 0), min(high, remaining[i])
        if required is not None:
            if required < 0 or required > units[i]:
                return False
            low = max(low, required * weights[-1])
            high = min(high, required * w)
        if -(-low // step[i]) > high // step[i]:
            return False
        if i == n - 1:
            return True
        start = max(0, -((remaining[i + 1] - low) // w))
        stop = min(limits[i], high // w)
        if required is not None:
            # The unallocated cases can contribute at most the next weight,
            # and at least the final weight, for each remaining success.
            next_weight, last_weight = weights[i + 1], weights[-1]
            start = max(
                start, required - units[i + 1], -((required * next_weight - low) // (w - next_weight))
            )
            stop = min(stop, required, (high - required * last_weight) // (w - last_weight))
            if i == n - 2:
                return start <= stop
        for take in range(stop, start - 1, -1):
            rest = None if required is None else required - take
            if visit(i + 1, low - take * w, high - take * w, rest):
                return True
        return False

    return visit(0, lo, hi, count)


class Grid:
    """One case in a size-s group contributes L/s units out of L times group count."""

    def __init__(self, sizes):
        self.period = lcm(*(s for s, _ in sizes))
        self.denominator = self.period * sum(m for _, m in sizes)
        self.weights = [self.period // s for s, _ in sizes]
        self.cases = [s * m for s, m in sizes]

    def check(self, value, scale, *, cap=1, count=None):
        lo, hi = interval(value, self.denominator, scale)
        limits = self.cases
        if cap is not None:
            maximum = self.denominator * cap
            hi = min(hi, maximum)
            if lo + hi > maximum:
                lo, hi = maximum - hi, maximum - lo
                if count is not None:
                    count = sum(self.cases) - count
        if lo > hi:
            raise ValueError("rounded value is off the integer grid")
        if count is None and self.weights[-1] * scale <= self.denominator:
            # One sufficiently large group fills the spaces between whole-group totals.
            return
        if cap != 1:
            # For cost meters, every residue mod L is a sum of fewer than s units
            # of each weight L/s. Above that bound we can add whole L blocks.
            # The capped meters allow at least two such blocks per group, and the
            # upper half was reflected above. This avoids searches over huge costs.
            if hi >= self.period * len(self.weights):
                return
            limits = [
                min(cases * cap, hi // w) if cap is not None else hi // w
                for cases, w in zip(self.cases, self.weights)
            ]
        if not _possible(self.weights, limits, lo, hi, count):
            raise ValueError("value cannot arise from this group-size histogram")
