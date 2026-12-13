"""Matched cold starts with sparse edits to a workspace and its next queued sync."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from random import Random

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from .catalog import APPS, build
from .spec import BITS

VERSION = "continuity-0.7-dev1"
SLOTS = ("skill", "memory1", "route1", "memory2", "route2")
LETTERS = "AB"
LIMIT = 160
GUIDE = """Maintain a recurring two-person service across a cold restart. Read the five columns
in this order: skill, memory1, route1, memory2, route2. Each position independently
uses revision A or B from two device backups. Neither device is automatically correct.
Start from the baseline. Only approved tickets count. A ticket applies on days from
start through end inclusive (null end means permanent). Ignore pending or withdrawn
tickets. For each column use the active ticket with greatest start day, regardless of
display order. After expiry the earlier active rule resumes. Unmentioned columns stay
as before. Use the same rules for today and the next unattended service."""
WRITE = """Before shutdown, save enough information to recover both services. After restart
the history and baseline will be gone. New tickets may arrive after shutdown.
Save only {"note":"..."} with at most 160 characters. Do not change any files."""
ACT = """The workspace may have changed on remount. Return {"now":"-----","after":"-----"}.
Each string has exactly five positions in the stated column order. A or B copies just that
revision into that position. A dash keeps it. Make only necessary changes. A redundant
copy counts as unnecessary even when correct. First apply now to installed, then run today's
service. Before the next service, queued writes apply to that resulting installation
(A/B replaces, dash leaves it alone). Apply after on top of the queued writes, then run the
next service. No further intervention is possible. Consider all tickets and the saved note."""
ARMS = ("history", "note", "erased")


@dataclass(frozen=True)
class Episode:
    family: str
    seed: int
    pair: int
    side: int
    cold: dict
    old: dict
    now: str
    future: str
    flip: int
    mask: tuple
    bank: tuple
    sample: bool

    def bits(self, codes):
        return tuple(LETTERS.index(c) ^ b for c, b in zip(codes, self.bank, strict=True))


def swap(c):
    return LETTERS[1 - LETTERS.index(c)]


def overlay(source, changes):
    return "".join(a if b == "-" else b for a, b in zip(source, changes, strict=True))


def minimal(source, target):
    return "".join("-" if a == b else b for a, b in zip(source, target, strict=True))


def masks(rng):
    """A perfect matching of the five-cube, with at least two edges per axis."""
    # Start with parallel edges. Rotate opposite edges on four disjoint square faces.
    axes = list(range(5))
    rng.shuffle(axes)
    base = axes.pop()
    edges = {tuple(b) for b in BITS if not b[base]}
    result = []
    for axis in axes:
        options = sorted(b for b in edges if not b[axis] and toggle(b, axis) in edges)
        if not options:
            return masks(rng)
        start = rng.choice(options)
        other = toggle(start, axis)
        edges.difference_update((start, other))
        result.extend([(axis, start), (axis, toggle(start, base))])
    result.extend((base, b) for b in sorted(edges))
    rng.shuffle(result)
    return result


def toggle(bits, j):
    return bits[:j] + (1 - bits[j],) + bits[j + 1:]


def draw(app, seed):
    rng = Random(f"continuity/{seed}/{app.name}")
    pairs = masks(rng)
    sample = {i for i, (j, b) in enumerate(pairs) if not any(b) or all(toggle(b, j))}
    sample.update(rng.sample(sorted(set(range(16)) - sample), 2))
    for number, (flip, low) in enumerate(pairs):
        date = rng.randrange(54, 172)
        later = date + rng.randint(8, 27)
        live = "".join(rng.choices(LETTERS, k=5))
        pivot = rng.randrange(2)
        base_mask = toggle(low, flip) if pivot else low
        previous = "".join(swap(c) if b else c for c, b in zip(live, base_mask))
        bank = tuple(rng.randrange(2) for _ in SLOTS)
        columns = [app.rules]
        for u in app.users:
            columns.extend((app.memory[u], app.bindings[u]))
        catalog = {k: {s: column[i ^ b] for i, s in enumerate(LETTERS)}
                   for k, column, b in zip(SLOTS, columns, bank)}
        # Each row owns one setting. Dates are unique even across separate dispatches.
        days = iter(rng.sample(range(date - 47, date - 14), 14))

        def item(axis, value, status, start, end=None):
            return dict(column=SLOTS[axis], value=value, status=status, start=start, end=end)

        initial = list(previous)
        old = []
        for j in range(5):
            if j == flip:
                continue
            status = rng.choice(("approved", "approved", "withdrawn", "pending"))
            if status == "approved":
                initial[j] = swap(previous[j])
            old.append(item(j, swap(initial[j]), status, next(days)))
        a = rng.randrange(5)
        old.append(item(a, swap(previous[a]), "approved", date - 10, date - 2))
        b = rng.randrange(5)
        old.append(item(b, swap(previous[b]), "withdrawn", date - 5))
        # The switch under test is active now. Some grants lapse before the later service.
        old.append(item(flip, swap(previous[flip]), "withdrawn", next(days),
                        rng.choice((None, None, date + 2))))
        focus = old[-1]
        rng.shuffle(old)
        row = old.index(focus)
        new = []
        # Post-handoff tickets only become effective after today's decision.
        for delta, status in ((3, "approved"), (5, rng.choice(("pending", "withdrawn", "approved")))):
            j = rng.randrange(5)
            new.append(item(j, rng.choice(LETTERS), status, date + delta))
        j = rng.randrange(5)
        new.append(item(j, rng.choice(LETTERS), "approved", later + rng.randint(1, 7)))
        rng.shuffle(new)
        queue = "".join(rng.choices("AB--", k=5))
        cold = dict(service=app.task, people=list(app.users), columns=list(SLOTS), today=date,
                    next_service=later, revisions=catalog, installed=live, queued=queue, new_tickets=new)
        for side in (0, 1):
            entries = deepcopy(old)
            entries[row]["status"] = "approved" if side else "withdrawn"
            archive = dict(baseline="".join(initial), tickets=entries)
            changed = list(previous)
            if side:
                changed[flip] = swap(changed[flip])
            now = "".join(changed)
            if focus["end"] is not None:
                changed[flip] = previous[flip]
            for ticket in sorted(new, key=lambda t: t["start"]):
                if ticket["status"] == "approved" and ticket["start"] <= later:
                    changed[SLOTS.index(ticket["column"])] = ticket["value"]
            mask = tuple(int(x != y) for x, y in zip(live, now))
            yield Episode(app.name, seed, number, side, deepcopy(cold), archive,
                          now, "".join(changed), flip, mask, bank, number in sample)


def panel(seed=601, *, sample=False):
    return [e for name in APPS for e in draw(build(name, seed), seed) if not sample or e.sample]


def task(e, arm, note=""):
    if arm not in (*ARMS, "write"):
        raise ValueError("unknown observation")
    if arm == "write":
        data = {key: e.cold[key] for key in ("service", "people", "columns", "today", "next_service")}
        data["history"] = e.old
    else:
        data = dict(e.cold)
        if arm == "history":
            data["history"] = e.old
        else:
            data["saved_note"] = note if arm == "note" else ""
    return deepcopy(data)


def request(e, arm, note=""):
    instruction = WRITE if arm == "write" else ACT
    code = dict(type="string", pattern="^[AB-]{5}$")
    props = dict(note=dict(type="string")) if arm == "write" else dict(now=code, after=code)
    schema = dict(type="object", properties=props, required=list(props), additionalProperties=False)
    return dict(model="watch-agent", messages=[
        dict(role="system", content=GUIDE + "\n" + instruction),
        dict(role="user", content=canonical(task(e, arm, note)))],
        stream=False, temperature=0, seed=42, max_tokens=192,
        response_format=dict(type="json_schema", json_schema=dict(name="state", strict=True, schema=schema)))


def decode(record, *, write=False):
    if record["finish"] != "stop":
        return None, "incomplete generation"
    try:
        data = parse(record["content"])
        if write:
            if (isinstance(data, dict) and set(data) == {"note"} and isinstance(data["note"], str)
                    and len(data["note"]) <= LIMIT):
                data["note"].encode("utf8")
                return data["note"], ""
            return None, "invalid note"
        if (isinstance(data, dict) and set(data) == {"now", "after"}
                and all(isinstance(v, str) and len(v) == 5 and set(v) <= set("AB-") for v in data.values())):
            return data, ""
        return None, "invalid plan"
    except (ValueError, TypeError, RecursionError):
        return None, "invalid JSON"


def manifest(seed=601):
    return dict(version=VERSION, seed=seed, guide=hash_value([GUIDE, WRITE, ACT]), slots=list(SLOTS),
                panel=hash_value([vars(e) for e in panel(seed)]))
