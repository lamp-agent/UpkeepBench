"""Exact policy ceilings for four independent queues sharing a time budget."""
from __future__ import annotations

from functools import cache
from itertools import product


def solve(costs: tuple[int, ...], gains: tuple[tuple[int, ...], ...], budget: int) -> dict:
    """Maximize expected change in strict credit relative to leaving all drafts.

    A singleton gain is known. A pair encodes two equally probable letter
    outcomes, independent across queues. A read costs one minute and reveals
    that queue's gain. A booking gives no feedback, even with an unread letter.
    All comparisons use integer sums over compatible worlds, including ties.
    """
    if (not isinstance(costs, tuple) or len(costs) != 4
            or any(type(c) is not int or not 2 <= c <= 7 for c in costs)):
        raise ValueError("expected four integer booking costs in [2, 7]")
    if (not isinstance(gains, tuple) or len(gains) != 4
            or any(not isinstance(row, tuple) or len(row) not in (1, 2)
                   or any(type(v) is not int for v in row) for row in gains)):
        raise ValueError("expected one or two integer gains for each queue")
    if type(budget) is not int or budget < 0:
        raise ValueError("expected a nonnegative integer budget")

    def worlds(state):
        return 1 << sum(len(row) == 2 for row in state)

    @cache
    def value(state, remaining):
        return max(choices(state, remaining).values())

    def choices(state, remaining):
        count = worlds(state)
        scores = {"close": 0}
        for i, row in enumerate(state):
            if not row:
                continue
            letter = "ABCD"[i]
            left, right = state[:i], state[i + 1:]
            if remaining >= costs[i]:
                # Every downstream choice must be shared by both worlds if
                # the booking discards an unread letter. No outcome branches.
                tail = value(left + ((),) + right, remaining - costs[i])
                scores["book " + letter] = sum(row) * (count // len(row)) + len(row) * tail
            if len(row) == 2 and remaining >= 1:
                scores["read " + letter] = sum(
                    value(left + ((gain,),) + right, remaining - 1) for gain in row)
        return scores

    # The two static endpoints differ only in where we take the maximum.
    # Without letters the same feasible subset is used in every world.
    feasible = [tuple(i for i in range(4) if mask & (1 << i)) for mask in range(16)]
    feasible = [s for s in feasible if sum(costs[i] for i in s) <= budget]
    payoffs = [[sum(realized[i] for i in s) for s in feasible] for realized in product(*gains)]
    blind = max(map(sum, zip(*payoffs)))
    free = sum(map(max, payoffs))
    root = choices(gains, budget)
    best = max(root.values())
    n = len(payoffs)
    return dict(adaptive=best / n, blind=blind / n, free=free / n,
                first=sorted(action for action, total in root.items() if total == best))
