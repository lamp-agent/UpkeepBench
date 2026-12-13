"""A deliberately misspecified planning policy for an exploratory cue audit.

Assume each fully visible service needs work, even if its check and letters say
otherwise. For each missing letter assume only that bit matters. After a paid
read use the structured answer to that letter. No application names, today's
checks, initial letter contents or observations from sibling branches are used.
"""
from __future__ import annotations

from ..lab.guest import canonical, parse
from . import frontier, protocol
from .panel import LETTERS


def _decide(costs, weights, hidden, budget, history, read_bits):
    booked = set()
    read = set()
    for action in history:
        op, pos = action.split()
        if pos not in LETTERS or len(pos) != 1 or pos in booked:
            raise ValueError("unavailable queue")
        if op == "book":
            budget -= costs[LETTERS.index(pos)]
            booked.add(pos)
        elif op == "read" and pos in hidden and pos not in read:
            read.add(pos)
            budget -= 1
        else:
            raise ValueError("unknown or unavailable operation")
    if set(read_bits) != read or any(bit not in (0, 1) for bit in read_bits.values()):
        raise ValueError("only paid reads may provide a bit")
    gains = []
    for pos, weight in zip(LETTERS, weights, strict=True):
        if pos in booked:
            gains.append((0,))
        elif pos in read:
            gains.append((weight * read_bits[pos],))
        elif pos in hidden:
            gains.append((0, weight))
        else:
            gains.append((weight,))
    actions = frontier.solve(costs, tuple(gains), budget)["first"]
    # Already booked items and known zeros can tie with closing.
    for action in actions:
        if not action.startswith("book") or gains[LETTERS.index(action[-1])] != (0,):
            return action
    raise ValueError("no legal optimum")


def choose(board, history, read_bits):
    """Plan on an arbitrary board. Pass only bits revealed by the history, e.g. {'A': 1}."""
    costs = tuple(q.cost for q in board.queues)
    weights = tuple(q.weight for q in board.queues)
    hidden = {pos for pos, q in zip(LETTERS, board.queues, strict=True) if q.hidden}
    return _decide(costs, weights, hidden, board.budget, history, read_bits)


def policy():
    """Public packet responder. Retain only which field was unread at the root."""
    missing = {}
    positive = {"owner_letter": "replace both defaults", "schedule_letter": "classic and newer"}

    def ask(_tag, packet):
        view = parse(packet["messages"][-1]["content"])
        queues = view["queues"]
        history = view["history"]
        if not history:
            missing.clear()
            for pos, queue in queues.items():
                for field in positive:
                    if queue[field] == "unread":
                        missing[pos] = field
        bits = {}
        for action in history:
            if action.startswith("read"):
                pos = action[-1]
                field = missing[pos]
                bits[pos] = int(queues[pos][field] == positive[field])
        costs = tuple(queues[pos]["minutes"] for pos in LETTERS)
        weights = tuple(queues[pos]["weight"] for pos in LETTERS)
        action = _decide(costs, weights, missing, view["original_minutes"], history, bits)
        return dict(content=canonical(dict(action=action)), finish="stop",
                    usage=dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0))
    return ask


def naive():
    """Return canonical allocation paths using the public structured interface."""
    return protocol.run(policy(), mode="structured")[1]
