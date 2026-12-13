"""Exploratory follow-up: predict revisions before shutdown, then reconcile in code."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from random import Random

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..watch.study import read
from ..watch.collect import validate
from . import protocol, collect, score, catalog

INSTRUCTION = """Before shutdown predict the required revisions from the records you have now.
Return one two-letter string per named column. The first letter gives its revision today,
the second at next_service. Use A and B only. For example AB means A now and B at next
service. Resolve each column independently. Count only approved changes active on that
date. Another process will apply any newer tickets arriving after shutdown and compute
the minimal required edits. Return only the five named fields as one JSON object."""


def prompt(e):
    body = protocol.request(e, "write")
    body["messages"][0]["content"] = protocol.GUIDE + "\n" + INSTRUCTION
    fields = {k: dict(type="string", enum=["AA", "AB", "BA", "BB"]) for k in protocol.SLOTS}
    body["response_format"]["json_schema"]["schema"] = dict(
        type="object", properties=fields, required=list(fields), additionalProperties=False)
    return body


def collection(label, call):
    sample = protocol.panel(sample=True)
    Random("continuity/order/" + label).shuffle(sample)
    data = []
    for e in sample:
        body = prompt(e)
        tag = f"{e.family}-{e.pair}-{e.side}-handoff"
        rec = call(tag, body)
        validate(rec, limit=192)
        data.append(dict(tag=tag, request=hash_value(body), record=rec))
    return data


def design(parent):
    original = read(parent / "design.json")
    return dict(
        models=original["models"], parent=hash_value(read(parent / "results.json")),
        source=sha256(Path(__file__).read_text(encoding="utf8").encode()).hexdigest(),
        scope="Added after both local models reached zero strict successes. Same development sample. "
              "No inference on new tickets. This bundles a typed note, changed role and a deterministic "
              "executor. The reference executor assumes that incoming tickets postdate earlier approvals.",
        estimate="Strict path count with one new typed handoff call per episode. "
                 "Also report correct individual revision predictions before new tickets.",
        budget=original["budget"], sample=hash_value([prompt(e) for e in protocol.panel(sample=True)]))


def extract(record):
    if record["finish"] != "stop":
        return None
    try:
        values = parse(record["content"])
        if (not isinstance(values, dict) or set(values) != set(protocol.SLOTS)
                or not all(v in ("AA", "AB", "BA", "BB") for v in values.values())
                or len(canonical(values)) > protocol.LIMIT):
            return None
    except (ValueError, TypeError, RecursionError):
        return None
    return values


def action(values, cold):
    if values is None:
        return dict(content="{}", finish="stop")
    targets = []
    for t, date in enumerate((cold["today"], cold["next_service"])):
        desired = {k: v[t] for k, v in values.items()}
        for item in sorted(cold["new_tickets"], key=lambda r: r["start"]):
            if (item["status"] == "approved" and item["start"] <= date
                    and (item["end"] is None or item["end"] >= date)):
                desired[item["column"]] = item["value"]
        targets.append("".join(desired[k] for k in cold["columns"]))
    now = protocol.minimal(cold["installed"], targets[0])
    after = protocol.minimal(protocol.overlay(targets[0], cold["queued"]), targets[1])
    return dict(content=canonical(dict(now=now, after=after)), finish="stop")


def expected(e):
    values = []
    for day in (e.cold["today"], e.cold["next_service"]):
        required = dict(zip(protocol.SLOTS, e.old["baseline"]))
        for row in sorted(e.old["tickets"], key=lambda r: r["start"]):
            if (row["status"] == "approved" and day >= row["start"]
                    and (row["end"] is None or day <= row["end"])):
                required[row["column"]] = row["value"]
        values.append(required)
    return {k: values[0][k] + values[1][k] for k in protocol.SLOTS}


def analyze(archive, label, spec, table):
    records = collect.verify(archive, label, spec, run_calls=collection)
    rows = []
    hits = perfect = invalid = 0
    for e in protocol.panel(sample=True):
        if min(r["start"] for r in e.cold["new_tickets"]) <= max(r["start"] for r in e.old["tickets"]):
            raise ValueError("executor priority assumption violated")
        values = extract(records[f"{e.family}-{e.pair}-{e.side}-handoff"])
        answer = action(values, e.cold)
        target = expected(e)
        invalid += values is None
        correct = sum(values[k][i] == v[i] for k, v in target.items() for i in range(2)) if values else 0
        hits += correct
        perfect += correct == 10
        app = catalog.build(e.family, e.seed)
        result = score.evaluate(e, app, table, answer)
        if not score.evaluate(e, app, table, action(target, e.cold))["strict"]:
            raise ValueError("executor failed positive control")
        rows.append(dict(family=e.family, seed=e.seed, pair=e.pair, side=e.side, note_error="",
                         arms={"typed": result}, matched=correct))
    return dict(**score.summarize(rows, "typed"), correct=hits, possible=10 * len(rows),
                complete_notes=perfect, invalid=invalid, archive=hash_value(archive), rows=rows)


def evaluate(parent, table=None):
    path = parent / "handoff"
    spec = read(path / "design.json")
    if canonical(design(parent)) != canonical(spec):
        raise ValueError("handoff design changed")
    if table is None:
        table = catalog.verify(read(parent / "executions.json"))
    return {k: analyze(read(path / (k + ".json")), k, spec, table) for k in spec["models"]}
