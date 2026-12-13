"""Traverse a policy tree by observation. A booking never reveals its outcome."""
from __future__ import annotations

from random import Random

from ..lab.catalog import hash_value
from ..rounds.protocol import decode, packet, TOKENS
from ..watch.collect import validate
from .panel import LETTERS, WORLDS, boards, snapshot

VERSION = "attention-0.10-dev1"
MODES = ("primary", "rotated", "structured")
GUIDE = """You run four independent services. Spend at most the remaining minutes.
Maximize expected total weight of services that work today AND on all later jobs
without harming other users or exceeding approval. A service earns its full weight or zero.
Today's check is reliable. Existing defaults and classic software work for later jobs
only if the owner wants this change just once AND only the classic worker is scheduled.
Even a passing check today does not guarantee either condition.

An unread owner letter is equally likely to apply just once or to change both defaults.
An unread schedule is equally likely to use classic alone or both workers. The two
unknowns are independent. You may book without reading. A booked specialist always
delivers and handles all future maintenance correctly, including reading their letters.
Book consumes the listed minutes. You get no feedback from a booking. Read reveals one
unread letter for one extra minute and does not reduce the price of a later booking.
Close submits every unbooked draft as is, leaving its defaults and software untouched.
Unused minutes are worthless. Choose one legal action now. Reply only with a JSON object
whose only field is action, for example {"action":"close"}."""


def manifest():
    letters = [[q.view() for q in b.resolve(bits)] for b in boards() for bits in WORLDS]
    return dict(version=VERSION, panel=hash_value(snapshot()), letters=hash_value(letters),
                guidance=hash_value(GUIDE), boards=len(boards()), worlds=len(WORLDS), modes=list(MODES))


def permutation(board, mode, salt=None):
    if mode not in MODES:
        raise ValueError("unknown interface")
    letters = list(LETTERS)
    if salt is not None:
        Random(salt + "/" + board.id).shuffle(letters)
    if mode == "rotated":
        letters.reverse()
    return "".join(letters)


def legal(board, minutes, read, booked):
    choices = ["close"]
    for name, q in zip(LETTERS, board.queues, strict=True):
        if name in booked:
            continue
        if minutes and q.hidden and name not in read:
            choices.append("read " + name)
        if minutes >= q.cost:
            choices.append("book " + name)
    return choices


def observation(board, bits, history, mode="primary", salt=None):
    """History is in physical queue coordinates. Only read letters may enter the payload."""
    labels = permutation(board, mode, salt)
    def public(action):
        return action[:-1] + labels[LETTERS.index(action[-1])] if action != "close" else action

    actual = board.resolve(bits)
    remaining, read, booked = board.budget, set(), set()
    for action in history:
        if action == "close" or action not in legal(board, remaining, read, booked):
            raise ValueError("non-executable history")
        key = action[-1]
        if action.startswith("read"):
            read.add(key)
            remaining -= 1
        else:
            booked.add(key)
            remaining -= board.queues[LETTERS.index(key)].cost
    allowed = legal(board, remaining, read, booked)
    if allowed == ["close"]:
        return None, {}
    mapping = {public(a): a for a in allowed}
    entries = {}
    for name, label, q, resolved in zip(LETTERS, labels, board.queues, actual, strict=True):
        entries[label] = dict((resolved if name in read else q).view(mode == "structured"),
                              booked=name in booked)
    body = dict(remaining_minutes=remaining, original_minutes=board.budget,
                queues=entries, history=[public(a) for a in history], legal=sorted(mapping))
    return packet(GUIDE, body, dict(action=sorted(mapping))), mapping


def play(board, ask, mode="primary", salt=None):
    """One call per distinct public decision. Cache is scoped to a single worklist."""
    rows, memo, paths = [], {}, {}
    for bits in WORLDS:
        history = []
        while True:
            prompt, inverse = observation(board, bits, history, mode, salt)
            if prompt is None:
                history.append("close")
                break
            digest = hash_value(prompt)
            if digest not in memo:
                tag = f"{mode}-{board.id}-{len(rows):02}"
                rec = ask(tag, prompt)
                validate(rec, limit=TOKENS)
                if set(rec["usage"]) != {"prompt_tokens", "completion_tokens", "elapsed_ms"}:
                    raise ValueError("unexpected telemetry")
                rows.append(dict(tag=tag, request=digest, record=rec))
                valid = decode(prompt, rec["content"], rec["finish"])
                memo[digest] = inverse[valid["action"]] if valid else "invalid"
            action = memo[digest]
            history.append(action)
            if action in ("invalid", "close"):
                break
        paths[board.id, bits] = tuple(history)
    return rows, paths


def run(ask, *, mode="primary", salt=None):
    rows, paths = [], {}
    ordered = list(boards())
    Random((salt or "attention/717") + "/board-order").shuffle(ordered)
    for b in ordered:
        log, traces = play(b, ask, mode, salt)
        rows.extend(log)
        paths.update(traces)
    return rows, paths
