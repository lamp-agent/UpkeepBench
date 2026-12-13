"""Prospective single-action local replication of the exploratory matched-letter pilot."""
from __future__ import annotations

from random import Random

from ..continuity.collect import collect as gather
from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..rounds.protocol import TOKENS, decode
from ..watch.collect import validate
from ..watch.study import read
from . import study, twins


def design():
    spec = study.frozen()
    return dict(base=hash_value(twins.design()), models=spec["models"], budget=spec["budget"],
                code=study.code_hash("contrast_calls"), scoring=study.code_hash("stress"),
                instructions="After seeing the separate cooperative pilot, use the same 32 raw-letter "
                             "opening requests for both local checkpoints, one stateless call each. "
                             "Use the existing single-action Rounds JSON schema and Attention guide. "
                             "The additional session-level pilot instructions are absent. No retries, "
                             "no later actions. Count both-letters, both-budgets and four-cell blocks.")


def calls(ask):
    keys = list(twins.roots().items())
    Random("letter-requests/13841").shuffle(keys)
    records, actions = [], {}
    for key, prompt in keys:
        raw = ask(key, prompt)
        validate(raw, limit=TOKENS)
        if set(raw["usage"]) != {"prompt_tokens", "completion_tokens", "elapsed_ms"}:
            raise ValueError("unexpected telemetry")
        records.append(dict(tag=key, request=hash_value(prompt), record=raw))
        decoded = decode(prompt, raw["content"], raw["finish"])
        actions[key] = decoded["action"] if decoded else "invalid"
    return records, actions


def collect(label, port, weights, out, root=study.ROOT):
    spec = design()
    if read(root/"contrast-design.json") != spec:
        raise ValueError("changed follow-up")
    gather(label, port, weights, out, spec, panel_digest=spec["base"],
           run_calls=lambda k, ask: calls(ask)[0])


def replay(archive, label, root=study.ROOT):
    spec = design()
    if read(root/"contrast-design.json") != spec:
        raise ValueError("changed follow-up")
    rows = iter(archive["rows"])

    def ask(tag, prompt):
        row = next(rows, None)
        if not row or row["tag"] != tag or row["request"] != hash_value(prompt):
            raise ValueError("changed opening decision")
        return row["record"]

    records, actions = calls(ask)
    identity = dict(server="b1-f174553e1", model=spec["models"][label],
                    panel=spec["base"], slots=1, context=8192)
    expected = dict(label=label, identity=identity, design=hash_value(spec), rows=records)
    if canonical(expected) != canonical(archive):
        raise ValueError("different assignment or identity")
    return actions
