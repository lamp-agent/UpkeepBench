"""Account separately for scarce time, allocation choices and desk execution errors."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
from functools import cache
from itertools import product

from . import desks, frontier, protocol
from .panel import LETTERS, WORLDS, boards


def possible(q):
    return (q.reveal(0), q.reveal(1)) if q.hidden else (q,)


def gains(board, grades, desk):
    def change(q):
        return q.weight * (int(grades[desk][q.key]["strict"]) - int(grades["hold"][q.key]["strict"]))
    return tuple(tuple(change(v) for v in possible(q)) for q in board.queues)


def mean(row):
    return Fraction(sum(row), len(row))


def random_gain(costs, payoff, minutes):
    """Exact expectation under repeated uniform sampling among affordable bookings."""
    @cache
    def value(left, available):
        legal = [i for i in available if costs[i] <= left]
        if not legal:
            return Fraction()
        return sum(mean(payoff[i]) + value(left-costs[i], available-{i}) for i in legal) / len(legal)
    return value(minutes, frozenset(range(4)))


def controls(kind):
    """No readings. Give the density rule a perfect semantic parser, no unknown answers."""
    if kind not in ("hold", "failed", "greedy", "cheapest"):
        raise ValueError("unknown policy")
    traces = {}
    for b in boards():
        indices = list(range(4))
        if kind == "hold":
            indices = []
        elif kind == "failed":
            indices = [i for i, q in enumerate(b.queues) if q.worker]
        elif kind == "cheapest":
            indices.sort(key=lambda i: b.queues[i].cost)
        else:
            density = [Fraction(q.weight, q.cost) *
                       (1 if (q.worker or q.owner or q.schedule) else Fraction(1, 2) if q.hidden else 0)
                       for q in b.queues]
            indices = sorted((i for i in indices if density[i]), key=lambda i: -density[i])
        minutes, plan = b.budget, []
        for i in indices:
            if minutes >= b.queues[i].cost:
                minutes -= b.queues[i].cost
                plan.append("book " + LETTERS[i])
        for bits in WORLDS:
            traces[b.id, bits] = (*plan, "close")
    return traces


def ceiling(board, grades, desk):
    costs = tuple(q.cost for q in board.queues)
    payoff = gains(board, grades, desk)
    base = sum(q.weight * grades["hold"][q.key]["strict"]
               for bits in WORLDS for q in board.resolve(bits))
    result = frontier.solve(costs, payoff, board.budget)
    values = {k: base + int(result[k] * len(WORLDS)) for k in ("adaptive", "blind", "free")}
    return dict(**values, hold=base, first=result["first"])


def limits(grades):
    """Totals count each of four equiprobable worlds once. No individual-round rounding."""
    per_desk, random = {}, Fraction()
    for desk in grades:
        if desk == "hold":
            continue
        details = {b.id: ceiling(b, grades, desk) for b in boards()}
        per_desk[desk] = {k: sum(row[k] for row in details.values()) for k in
                          ("adaptive", "blind", "free", "hold")}
        per_desk[desk]["boards"] = details
    for b in boards():
        random += len(WORLDS) * random_gain(tuple(q.cost for q in b.queues),
                                            gains(b, grades, "oracle"), b.budget)
    return per_desk, random + per_desk["oracle"]["hold"]


@cache
def _optimal(costs, payoff, minutes):
    return frontier.solve(costs, payoff, minutes)["adaptive"]


def regret(costs, payoff, minutes, action):
    """Opportunity loss against optimal continuation at THIS public history."""
    optimum = _optimal(costs, payoff, minutes)
    if action in ("close", "invalid"):
        return optimum
    op, letter = action.split()
    i = LETTERS.index(letter)
    before, row, after = payoff[:i], payoff[i], payoff[i+1:]
    if op == "read":
        value = sum(_optimal(costs, before + ((v,),) + after, minutes-1) for v in row) / 2
    else:
        # A booked service no longer contributes to continuation value.
        value = float(mean(row)) + _optimal(costs, before + ((0,),) + after, minutes-costs[i])
    return optimum - value


def evaluate(paths, grades, bounds):
    """Reject impossible or clairvoyant traces even if their aggregate score looks reasonable."""
    if set(paths) != set(product([b.id for b in boards()], WORLDS)):
        raise ValueError("incomplete policy")
    totals = {name: Counter() for name in bounds}
    counts = Counter(reads=0, invalid_paths=0, spent=0, available=0, optimal_first=0, read_first=0)
    losses = Counter(book=0, read=0, close=0, invalid=0)
    metrics, matched = [], []
    for b in boards():
        by_observation = {}
        ceiling_here = bounds["oracle"]["boards"][b.id]
        costs = tuple(q.cost for q in b.queues)
        results = Counter()
        for bits in WORLDS:
            history = paths[b.id, bits]
            if not history or history[-1] not in ("close", "invalid"):
                raise ValueError("incomplete policy trace")
            resolved = b.resolve(bits)
            read, booked = set(), set()
            minutes = b.budget
            payoff = list(gains(b, grades, "oracle"))
            for turn, action in enumerate(history):
                # Worlds agree whenever prior actions AND all read letters agree.
                key = tuple(history[:turn]), tuple(resolved[LETTERS.index(k)].key for k in sorted(read))
                if by_observation.setdefault(key, action) != action:
                    raise ValueError("actions depend on unobserved correspondence")
                legal = protocol.legal(b, minutes, read, booked)
                if ((action not in legal and (action != "invalid" or len(legal) == 1))
                        or (action in ("close", "invalid") and turn != len(history)-1)):
                    raise ValueError("invalid policy trace")
                delta = regret(costs, tuple(payoff), minutes, action)
                if delta < 0:
                    raise ValueError("negative opportunity loss")
                losses[action.split()[0]] += delta
                if action in ("close", "invalid"):
                    break
                letter = action[-1]
                i = LETTERS.index(letter)
                if action.startswith("read"):
                    read.add(letter)
                    minutes -= 1
                    bit = getattr(resolved[i], b.queues[i].hidden)
                    payoff[i] = (payoff[i][bit],)
                else:
                    booked.add(letter)
                    minutes -= costs[i]
                    payoff[i] = (0,)
            counts.update(reads=len(read), invalid_paths=int(history[-1]=="invalid"),
                          spent=b.budget-minutes, available=b.budget)
            mask = [k in booked for k in LETTERS]
            for desk in totals:
                rows = [(q.weight, grades[desk if selected else "hold"][q.key])
                        for q, selected in zip(resolved, mask, strict=True)]
                score = desks.summarize(rows, mask)
                totals[desk].update(score)
                results[desk] += score["points"]
        first = paths[b.id, WORLDS[0]][0]
        optimal = first in ceiling_here["first"]
        counts.update(optimal_first=int(optimal), read_first=int(first.startswith("read")))
        matched.append(optimal)
        weight = len(WORLDS)*sum(q.weight for q in b.queues)
        metrics.append(dict(id=b.id, points=results["oracle"], weight=weight, first=first, optimal=optimal,
                            paid_limit=ceiling_here["adaptive"], by_desk=dict(results)))
        if any(results[d] > bounds[d]["boards"][b.id]["adaptive"] for d in totals):
            raise ValueError("policy exceeded the information bound")
    ref = totals["oracle"]
    if sum(losses.values()) != bounds["oracle"]["adaptive"] - ref["points"]:
        raise ValueError("opportunity losses must telescope to the observed shortfall")
    differences, leave_one_out = [], []
    for i in range(0, len(metrics), 2):
        pair = metrics[i:i+2]
        differences.append(pair[1]["points"] - pair[0]["points"])
        left = ref["points"] - sum(item["points"] for item in pair)
        weight = ref["weight"] - sum(item["weight"] for item in pair)
        leave_one_out.append(left / weight)
    return dict(**ref, **counts, pairs=sum(a and b for a,b in zip(matched[::2], matched[1::2])),
                by_desk={k: dict(v) for k,v in totals.items()}, loss=dict(losses), boards=metrics,
                extra_minutes_effect=differences, leave_pair_out=leave_one_out)


def world_free(board, bits, grades):
    """Best score in one fully revealed assignment of the two letters."""
    qs = board.resolve(bits)
    return max(sum(q.weight * grades["oracle" if flag else "hold"][q.key]["strict"]
                   for q, flag in zip(qs, mask, strict=True)) for mask in product((0,1), repeat=4)
               if sum(q.cost for q, flag in zip(qs, mask, strict=True) if flag) <= board.budget)


def report(paths, grades):
    bounds, random = limits(grades)
    primary = {name: value["primary"] for name, value in paths.items()}
    for kind in ("hold", "greedy", "cheapest", "failed"):
        primary[kind] = controls(kind)
    summary = {name: evaluate(policy, grades, bounds) for name, policy in primary.items()}
    weight = summary["hold"]["weight"]
    for kind in ("blind", "free", "adaptive"):
        summary[kind] = dict(weight=weight, points=bounds["oracle"][kind])
    summary["random"] = dict(weight=weight, points=float(random), exact=str(random))
    for label, modes in paths.items():
        metrics = summary[label]
        if label in grades:
            metrics["own"] = metrics["by_desk"][label]["points"]
        metrics["alternatives"] = {}
        for name, traces in modes.items():
            if name != "primary":
                alternative = evaluate(traces, grades, bounds)
                metrics["alternatives"][name] = alternative
                metrics[name] = alternative["points"]
    lists = []
    for b in boards():
        ceiling_here = bounds["oracle"]["boards"][b.id]
        worlds = [dict(bits=list(bits), free=world_free(b, bits, grades),
                       traces={key:list(policy[b.id, bits]) for key, policy in primary.items()})
                  for bits in WORLDS]
        if sum(w["free"] for w in worlds) != ceiling_here["free"]:
            raise ValueError("unexpected world ceiling")
        lists.append(dict(id=b.id, budget=b.budget, first=ceiling_here["first"],
                          queues=[q.display() for q in b.queues], worlds=worlds))
    return dict(boards=lists, summary=summary, limits=bounds)
