"""A separately scoped blind full-history diagnostic with batched assistant sessions."""
from __future__ import annotations

from random import Random

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from .catalog import APPS, build
from .protocol import panel, request, SLOTS
from .score import evaluate, summarize

BATCHES = 8


def packets():
    episodes = panel(sample=True)
    rng = Random("full-history assistant pilot")
    slices = [[] for _ in range(BATCHES)]
    for app in APPS:
        cases = [e for e in episodes if e.family == app]
        rng.shuffle(cases)
        for batch, e in zip(slices, cases, strict=True):
            batch.append(e)
    for batch in slices:
        rng.shuffle(batch)
        messages = [request(e, "history")["messages"] for e in batch]
        public = dict(instructions=messages[0][0]["content"],
                      jobs=[m[1]["content"] for m in messages])
        yield hash_value(public)[:16], public, batch


def design():
    return dict(
        mode="Exploratory full history only. Added after the Granite run. No note budget or token telemetry.",
        procedure="Eight fresh assistant sessions. Each sees exactly one case from each service and no twin, "
                  "with the public task instruction shared across eight jobs. No computation tools for solving. "
                  "Only read the assigned packet and submit the eight answers in order. No grading feedback. "
                  "Separate assisted diagnostic, no comparison of costs or inference budgets.",
        inputs=[hash_value(body) for _, body, _ in packets()])


def score(raw, ledger):
    data = []
    if set(raw) != {key for key, _, _ in packets()}:
        raise ValueError("incorrect pilot batches")
    for key, public, batch in packets():
        if raw[key]["request"] != hash_value(public):
            raise ValueError("incorrect pilot request")
        for e, line in zip(batch, raw[key]["answers"], strict=True):
            reply = dict(content=line, finish="stop")
            outcome = evaluate(e, build(e.family, e.seed), ledger, reply)
            data.append(dict(family=e.family, seed=e.seed, pair=e.pair, side=e.side,
                             flip=SLOTS[e.flip], note_error="", arms={"history": outcome}))
    return dict(history=summarize(data, "history"), rows=data)
