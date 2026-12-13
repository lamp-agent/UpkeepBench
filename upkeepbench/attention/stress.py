"""Audit the meaning of high scores under crossed changes to budget and correspondence."""
from __future__ import annotations

from random import Random

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..rounds.protocol import decode
from ..watch.study import read
from . import protocol, score, shortcuts, study, twins
from .panel import WORLDS


def summarize(actions, grades):
    if set(actions) != set(twins.roots()):
        raise ValueError("missing or extra worklists")
    results, letters, times, complete, correct = [], 0, 0, 0, 0
    for block in twins.blocks():
        passed, items = [], []
        for b in block:
            action = actions[b.id]
            prompt, available = protocol.observation(b, WORLDS[0], ())
            if action not in available and action != "invalid":
                raise ValueError("unavailable action")
            first = score.ceiling(b, grades, "oracle")["first"]
            if len(first) != 1:
                raise ValueError("non-unique target")
            loss = score.regret(tuple(q.cost for q in b.queues), score.gains(b, grades, "oracle"),
                                b.budget, action)
            if (loss == 0) != (action == first[0]):
                raise ValueError("decision value mismatch")
            passed.append(loss == 0)
            items.append(dict(id=b.id, action=action, expected=first[0], lost_if_optimal_later=loss))
        for i, j in ((0, 1), (2, 3), (0, 2), (1, 3)):
            if items[i]["expected"] == items[j]["expected"]:
                raise ValueError("matched intervention does not require a different action")
        correct += sum(passed)
        complete += all(passed)
        letters += (passed[0] and passed[2]) + (passed[1] and passed[3])
        times += (passed[0] and passed[1]) + (passed[2] and passed[3])
        results.append(items)
    return dict(correct=correct, letter_pairs=letters, time_pairs=times, complete=complete, blocks=results)


def audit(root, grades):
    if read(root/"twins-design.json") != twins.design():
        raise ValueError("changed paired letter intervention")
    naive = {b.id: shortcuts.choose(b, (), {}) for row in twins.blocks() for b in row}
    choices = twins.replay(read(root/"twins-pilot.json"))
    return dict(pilot=summarize(choices, grades), shortcut=summarize(naive, grades),
                masked_bound=16, masked_pairs=0)


def exchange(ask, salt):
    """Use independent menu permutations per price grid, shared within each matched block."""
    observations = []
    for i, block in enumerate(twins.blocks()):
        # One permutation per grid keeps the price and letter interventions matched.
        letters = list("ABCD")
        Random(f"contrast/{salt}/{i}").shuffle(letters)
        labels = "".join(letters)
        for b in block:
            # Generate the request from the reordered board so no IDs appear on the wire.
            shown = type(b)(b.id, b.budget, tuple(b.queues[labels.index(k)] for k in "ABCD"))
            packet, _ = protocol.observation(shown, WORLDS[0], ())
            observations.append((b.id, packet, labels))
    Random("contrast/order/" + salt).shuffle(observations)
    actions, log = {}, []
    for key, packet, labels in observations:
        text = ask(packet)
        if (not isinstance(text, str) or "\n" in text or "\r" in text or
                len(text.encode("utf8")) + 1 > 65536):
            raise ValueError("invalid action line")
        log.append(dict(request=hash_value(packet), content=text))
        valid = decode(packet, text)
        action = valid["action"] if valid else "invalid"
        if action not in ("close", "invalid"):
            action = action[:-1] + "ABCD"[labels.index(action[-1])]
        actions[key] = action
    return dict(transport="attention-letters-v1", design=hash_value(twins.design()), salt=salt,
                telemetry=None, rows=log), actions


def interact(reader, writer):
    from secrets import token_hex

    def ask(packet):
        writer.write(canonical(packet).encode("ascii") + b"\n")
        writer.flush()
        line = reader.readline(65537)
        if not line.endswith(b"\n") or len(line) > 65536:
            raise ValueError("invalid input line")
        return line[:-1].removesuffix(b"\r").decode("utf8")

    return exchange(ask, token_hex(32))[0]


def verify(data):
    from re import fullmatch
    salt = data.get("salt")
    if not isinstance(salt, str) or not fullmatch("[0-9a-f]{64}", salt):
        raise ValueError("invalid assignment")
    rows = iter(data["rows"])

    def ask(packet):
        row = next(rows, None)
        if not row or row.get("request") != hash_value(packet):
            raise ValueError("observation mismatch")
        return row.get("content")

    expected, actions = exchange(ask, salt)
    if canonical(expected) != canonical(data):
        raise ValueError("inconsistent answer log")
    return actions
