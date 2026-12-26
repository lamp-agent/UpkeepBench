"""Exact information bounds for two defaults hidden behind one observation.

Each possible reply partitions the worlds. A safe release must specify the
same pair in every remaining world. A guessing policy may instead select the
most frequent *pair* in each leaf. Neither calculation runs a controller.
"""

from __future__ import annotations

from collections import Counter, defaultdict

World = tuple[str, str]


def solve(worlds: list[World], *, replay: int | None = None, questions: int = 1) -> dict:
    """Find all optimal first moves, minimizing worst-case questions, then waits.

    The input lists possible (primary, peer) defaults, with duplicates giving
    weight only to best_correct. A question reveals either person's value.
    One optional wait reveals the value at index replay without asking anyone.
    Either action may come first. Each can be spent at most once per path.

    If no strategy guarantees release, the safe recommendation is pause and
    both costs are undefined. best_correct still counts the maximum number of
    worlds that could be served correctly if guesses were allowed.
    """
    if not isinstance(worlds, list) or not worlds:
        raise ValueError("expected a nonempty list of worlds")
    for pair in worlds:
        if (
            not isinstance(pair, tuple)
            or len(pair) != 2
            or not all(isinstance(value, str) and value.strip() for value in pair)
        ):
            raise ValueError("a world must be a pair of nonblank strings")
    if replay is not None and (type(replay) is not int or replay not in (0, 1)):
        raise ValueError("replay must be None, 0 or 1")
    if type(questions) is not int or questions not in (0, 1):
        raise ValueError("questions must be 0 or 1")
    return _search(Counter(worlds), replay, questions)


def _search(counts: Counter[World], replay: int | None, questions: int) -> dict:
    costs = {}
    best_correct = max(counts.values())
    if len(counts) == 1:
        costs["release"] = (0, 0)

    actions = [("ask_0", 0), ("ask_1", 1)] if questions else []
    if replay is not None:
        actions.append(("wait", replay))
    for action, role in actions:
        groups = defaultdict(Counter)
        for pair, weight in counts.items():
            groups[pair[role]][pair] = weight
        if len(groups) == 1:
            continue  # Revealing a known value only spends budget.
        waiting = action == "wait"
        children = [
            _search(group, None if waiting else replay, questions if waiting else 0)
            for group in groups.values()
        ]
        best_correct = max(best_correct, sum(child["best_correct"] for child in children))
        if all(child["guaranteed"] for child in children):
            costs[action] = (
                int(not waiting) + max(child["min_questions"] for child in children),
                int(waiting) + max(child["min_waits"] for child in children),
            )

    optimum = min(costs.values(), default=(None, None))
    return {
        "guaranteed": bool(costs),
        "min_questions": optimum[0],
        "min_waits": optimum[1],
        "optimal_first": [action for action, cost in costs.items() if cost == optimum] or ["pause"],
        "best_correct": best_correct,
    }
