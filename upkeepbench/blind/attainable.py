"""Check aggregate integer grids from the anonymous group-size histogram."""

from __future__ import annotations

from functools import lru_cache
from itertools import product
from math import gcd, lcm, prod

# Work bounds affect only how many extra contradictions we can establish.
# Large histograms still receive the individual grid and joint bound checks.
_MAX_VECTORS = 4096
_MAX_COMBINATIONS = 20000
_MAX_PACKED_BRANCHES = 8


def interval(value, denominator, scale):
    """All integer numerators that round to value, excluding odd endpoints at ties."""
    lower = (2 * value - 1) * denominator + value % 2
    upper = (2 * value + 1) * denominator - value % 2
    return max(0, -(-lower // (2 * scale))), upper // (2 * scale)


def _can_charge(weights, affected, branches, per_case, capacity):
    """Necessary lower bounds for one possible distribution of affected cases."""
    # Charge one branch per affected case. Moving any additional overrun to a
    # cheaper case with a free branch can only reduce the required cost.
    counts = list(affected)
    extra = branches - sum(affected)
    for i in reversed(range(len(weights))):
        moved = min(extra, (per_case - 1) * affected[i])
        counts[i] += moved
        extra -= moved

    # Each branch must fit on at least one meter. For every prefix from
    # heaviest to lightest, each meter pays a multiple of the prefix gcd.
    items = mass = step = 0
    for w, count in zip(weights, counts):
        if not count:
            continue
        items += count
        mass += count * w
        step = gcd(step, w)
        if items > sum(v // w for v in capacity) or mass > sum(v // step * step for v in capacity):
            return False
    if items > _MAX_PACKED_BRANCHES:
        return True

    # A single event cannot pay for a fraction of an overrun on two meters.
    # Try the heaviest branches first, with at most three choices per branch.
    charges = [w for w, n in zip(weights, counts) for _ in range(n)]

    def fits(index, remaining):
        if index == len(charges):
            return True
        cost = charges[index]
        for j, available in enumerate(remaining):
            if available >= cost:
                rest = remaining.copy()
                rest[j] -= cost
                if fits(index + 1, rest):
                    return True
        return False

    return fits(0, capacity)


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

    def check_joint(self, rates, scale, costs, budget, bad, branches, per_case):
        """A non-complete case belongs to the union of five failure sets."""
        d = self.denominator

        def bounds(name, complement=False):
            low, high = interval(rates[name], d, scale)
            high = min(high, d)
            return (d - high, d - low) if complement else (low, high)

        failures = [bounds(k, True) for k in ("first", "followup", "controls")]
        failures.extend((bounds("peer_harm"), bounds("over_budget")))
        union = bounds("complete", True)
        # Each overrun needs cap + 1 integer units on at least one meter.
        # Use the upper endpoint for costs and the lower one for affected cases.
        capacity = [interval(costs[k], d, 1000)[1] // (cap + 1) for k, cap in budget.items()]
        least, most = self.weights[-1], self.weights[0]
        affected = failures[-1][0]
        minimum = max(
            affected + (branches - bad) * least,
            per_case * affected - (per_case * bad - branches) * most,
        )
        if minimum > sum(capacity) or branches > sum(v // least for v in capacity):
            raise ValueError("insufficient costs for the affected cases and branches")

        # Every failure count in a size class is bounded by the weighted
        # total and by how much could have happened outside that class.
        lower = upper = 0
        for w, n in zip(self.weights, self.cases):
            outside = d - w * n
            lower += w * max(0, max(-((outside - low) // w) for low, _ in failures))
            upper += w * min(n, sum(high // w for _, high in failures))
        if upper < union[0] or lower > union[1]:
            raise ValueError("complete rate conflicts with group-size bounds")

        if prod(n + 1 for n in self.cases) > _MAX_VECTORS:
            return
        # Enumerate anonymous counts by size, never case identifiers or
        # assignments to individual groups. A single distribution must explain
        # the overrun rate, case count, branch spend and intersection together.
        targets = [*failures, union]
        options = [[] for _ in targets]
        for counts in product(*(range(n + 1) for n in self.cases)):
            total = sum(w * n for w, n in zip(self.weights, counts))
            for i, (low, high) in enumerate(targets):
                if not low <= total <= high:
                    continue
                if i == len(failures) - 1 and (
                    sum(counts) != bad
                    or not _can_charge(self.weights, counts, branches, per_case, capacity)
                ):
                    continue
                options[i].append(counts)
        if not all(options):
            raise ValueError("no feasible distribution of failures and overrun costs")
        if prod(map(len, options)) > _MAX_COMBINATIONS:
            return
        for *sets, combined in product(*options):
            # Within each size class every union cardinality from the largest
            # set up to the sum (capped at class size) is attainable.
            if all(max(sizes) <= count <= sum(sizes) for sizes, count in zip(zip(*sets), combined)):
                return
        raise ValueError("failure sets cannot explain the complete rate")
