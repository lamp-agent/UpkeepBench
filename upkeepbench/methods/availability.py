"""Exploratory follow-up on visible operation availability in archived Watch requests."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..watch.catalog import PAIRS
from ..watch.study import read
from . import formatting

MODELS = ("coder", "granite")
ARMS = ("schema", "dynamic")
MARKER = "Day 9 backup. Files different from today: "
DYNAMIC = deepcopy(formatting.FORMAT)
_options = DYNAMIC["json_schema"]["schema"]["properties"]["actions"]["items"]["oneOf"]
_options[:] = [o for o in _options if o["properties"]["op"]["const"] not in ("restore_all", "restore_skill")]


def design(original, *, study=None):
    study = original.parent / "methods-v0.6" if study is None else study
    spec = read(study / "format-design.json")
    archives = {}
    for label in MODELS:
        old = read(study / (label + ".json"))
        source = read(original / (label + ".json"))
        if (old["label"] != label or old["identity"] != source["identity"]
                or old["schema"] != hash_value(formatting.FORMAT)
                or old["specification"] != hash_value(spec)
                or spec["archives"][label] != hash_value(source)):
            raise ValueError("different source format experiment")
        formatting.verify(original, label, old["rows"])
        archives[label] = hash_value(old)
    return dict(
        panel=spec["panel"], archives=archives, models=list(MODELS), decision_count=80,
        schema=deepcopy(formatting.FORMAT), dynamic=deepcopy(DYNAMIC),
        motivation="Exploratory follow-up chosen after observing 124 rejections for unavailable restores "
                   "in the original schema arm. These same workflows provide no independent confirmation.",
        sample="All 10 decisions per workflow without a visible day 9 backup listing, across eight "
               "workflows per model. Include repeated requests. No selection by previous response.",
        intervention="Two fresh completions per archived pre-action state. Control uses the full schema. "
                     "Dynamic removes restore_all and restore_skill only. All other request fields stay "
                     "identical. Neither reply advances the trajectory.",
        ordering="Alternate first arm over eligible decisions within workflow. Schema first on index zero "
                 "when the first SHA-256 byte of canonical [family, label] is even, dynamic otherwise. "
                 "Five pairs per order in each workflow.",
        budget=dict(context=8192, seed=42, temperature=0, completion=1024, retries=0),
        outcome="Paired Watch transaction acceptance, including truncations and validation failures. "
                "Also report first occurrence per original request hash, rejection reasons, file changes "
                "and exact content and finish agreement with the previous schema response. "
                "Descriptive only. No execution or service-correctness inference.")


def visible_backup(body):
    """Only use the listing in the user message. The system guide always mentions backups."""
    text, = [m["content"] for m in body["messages"] if m["role"] == "user"]
    return any(line.startswith(MARKER) for line in text.partition("\n--- ")[0].splitlines())


def eligible(original, label):
    if label not in MODELS:
        raise ValueError("unknown availability model")
    selected, counts = [], Counter()
    for family, _, event, body, state, backup in formatting.snapshots(original, label):
        visible = visible_backup(body)
        if visible != (backup is not None):
            raise ValueError("backup listing disagrees with archived state")
        if not visible:
            selected.append((family, counts[family], event, body, state))
            counts[family] += 1
    if counts != {k: 10 for k in PAIRS}:
        raise ValueError("unexpected availability panel")
    return selected


def experiment(original, label, respond):
    rows = []
    for family, i, event, body, state in eligible(original, label):
        first = (i + int(hash_value([family, label])[:2], 16)) % 2
        order = ARMS[::-1] if first else ARMS
        key = event["key"]
        row = dict(family=family, key=key, day=event["day"], order=list(order),
                   original=event["request"], arms={})
        for arm in order:
            payload = formatting.request(body, "schema")
            if arm == "dynamic":
                payload["response_format"] = deepcopy(DYNAMIC)
            digest = hash_value(payload)
            record = respond(family, key, arm, payload)
            outcome = formatting.classify(record, state, event["day"], None)
            row["arms"][arm] = dict(request=digest, record=record, **outcome)
        rows.append(row)
    return rows


def collect(original, label, server, *, study=None):
    if (label not in MODELS or server.meta != read(original / (label + ".json"))["identity"]
            or server.spec != hash_value(design(original, study=study))):
        raise ValueError("availability model or design changed")

    def respond(family, key, arm, payload):
        if key == "start" and arm == "schema":
            print(family, flush=True)
        return server.call(f"{family}-{key}-{arm}", payload)

    server.finish(label=label, rows=experiment(original, label, respond))


def analysis(rows, historical):
    """Pair by decision, then show sensitivity to repeated Watch observations."""
    prior = {(r["family"], r["key"]): r["arms"]["schema"] for r in historical}
    unique = {}
    for r in rows:
        old = prior[r["family"], r["key"]]
        if old["request"] != r["arms"]["schema"]["request"]:
            raise ValueError("fresh control differs from historical schema request")
        unique.setdefault(r["original"], r)

    def counts(selected):
        transitions = Counter(tuple(r["arms"][a]["valid"] for a in ARMS) for r in selected)
        report = dict(n=len(selected), improved=transitions[False, True], worsened=transitions[True, False],
                      both=transitions[True, True], neither=transitions[False, False])
        for arm in ARMS:
            data = [r["arms"][arm] for r in selected]
            matches = sum(all(out["record"][k] == prior[r["family"], r["key"]]["record"][k]
                              for k in ("content", "finish")) for out, r in zip(data, selected))
            report[arm] = dict(accepted=sum(a["valid"] for a in data),
                               edits=sum(bool(a["edits"]) for a in data),
                               tokens=sum(a["record"]["usage"]["completion_tokens"] for a in data),
                               categories=dict(Counter(a["category"] for a in data)),
                               errors=dict(Counter(a["error"] for a in data if a["error"])),
                               matches=matches)
        report["delta"] = (report["improved"] - report["worsened"]) / len(selected)
        return report

    overall = counts(rows)
    return dict(overall=overall, first=counts(list(unique.values())), delta=overall["delta"],
                families={f: counts([r for r in rows if r["family"] == f])
                          for f in sorted({r["family"] for r in rows})},
                errors={a: overall[a]["errors"] for a in ARMS},
                matches={a: overall[a]["matches"] for a in ARMS})


def verify(original, label, rows):
    """Rebuild every decision in collection order, including both payload digests."""
    try:
        records = iter(out["arms"][arm]["record"] for out in rows for arm in out["order"])
        actual = experiment(original, label, lambda *args: next(records))
    except (TypeError, KeyError, StopIteration) as exc:
        raise ValueError("incomplete availability archive") from exc
    if canonical(actual) != canonical(rows):
        raise ValueError("inconsistent availability records")


def check(study, original):
    spec = read(study / "availability-design.json")
    if canonical(spec) != canonical(design(original, study=study)):
        raise ValueError("availability design or source archive changed")
    stats = {}
    for label in MODELS:
        trial = read(study / (label + "-availability.json"))
        old = read(study / (label + ".json"))
        if (trial["label"] != label or canonical(trial["identity"]) != canonical(old["identity"])
                or trial["specification"] != hash_value(spec)):
            raise ValueError("inconsistent availability provenance")
        verify(original, label, trial["rows"])
        stats[label] = analysis(trial["rows"], old["rows"])
    return stats
