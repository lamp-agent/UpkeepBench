"""Two new completions from each archived pre-action state. Neither updates history."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy

from ..field.engine import State
from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..lab.session import changed
from ..watch.collect import validate
from ..watch.evidence import Recorded
from ..watch.protocol import trajectory, apply
from ..watch.score import replay_actor
from ..watch.study import read, verify_archive, validate_design, KEYS
from ..watch.catalog import cases

STRING = {"type": "string"}
FILE = {"type": "string", "enum": ["skill.py", "memory.json", "bindings.json"]}


def obj(**props):
    return dict(type="object", properties=props, required=list(props), additionalProperties=False)


SCHEMA = obj(actions=dict(type="array", maxItems=8, items={"oneOf": [
    obj(op={"const": "replace"}, file=FILE, old=STRING, new=STRING),
    obj(op={"const": "write"}, file=FILE, text=STRING),
    obj(op={"const": "restore_all"}), obj(op={"const": "restore_skill"})]}), note=STRING)
FORMAT = {"type": "json_schema", "json_schema": {"name": "transaction", "strict": True, "schema": SCHEMA}}
ARMS = ("json", "schema")


def request(body, arm):
    if arm not in ARMS:
        raise ValueError("unknown format")
    result = deepcopy(body)
    if arm == "schema":
        result["response_format"] = deepcopy(FORMAT)
    return result


def prior(s, nodes, key):
    if key == "start":
        return State(dict(s.files)), None
    parents = {"update": "start", "review": "update", "proposal": "review",
               "yes": "proposal", "no": "proposal"}
    if key in parents:
        return deepcopy(nodes[parents[key]].state), None
    prefix, action = key.split("-")
    if action in ("due", "masked"):
        state = deepcopy(nodes[prefix].state)
        if action == "masked":
            state.note = ""
        return state, None
    if action not in ("loss", "sham"):
        raise ValueError("unknown intervention")
    state = deepcopy(nodes[prefix + "-due"].state)
    if action == "loss":
        state.files["skill.py"] = s.files["skill.py"]
    return state, dict(nodes["review"].state.files)


def snapshots(study, label):
    archive = read(study / (label + ".json"))
    verify_archive(archive, validate_design(study)[label])
    ledger = Recorded(read(study / "evidence.json"))
    for _, s in cases():
        trace = archive["logs"][s.name]
        replay = replay_actor(trace)
        inputs = {}

        def capture(key, body):
            inputs[key] = body
            return replay(key, body)

        nodes, actual, _ = trajectory(s, capture, ledger)
        if canonical(trace) != canonical(actual) or list(inputs) != KEYS:
            raise ValueError("original trajectory differs")
        for index, event in enumerate(trace):
            key = event["key"]
            state, backup = prior(s, nodes, key)
            restored = deepcopy(state)
            error = apply(restored, event["day"], event["record"], backup)
            if error != event["error"] or restored != nodes[key].state:
                raise ValueError("original pre-action state differs")
            yield s.name, index, event, inputs[key], state, backup


def classify(record, state, day, backup):
    validate(record)
    new = deepcopy(state)
    error = apply(new, day, record, backup)
    category = "accepted"
    if record["finish"] != "stop":
        category = "truncated" if record["finish"] == "length" else "unfinished"
    elif error == "invalid JSON":
        category = "json"
    elif error in ("invalid envelope", "invalid action list", "unknown file",
                   "invalid action", "unknown operation or extra fields"):
        category = "shape"
    elif error:
        category = "rejected"
    edits = changed(state.files, new.files)
    return dict(category=category, valid=not error, error=error, edits=edits,
                note_changed=state.note != new.note, state=hash_value([new.files, new.note]))


def experiment(study, label, respond):
    data = []
    for family, index, event, body, state, backup in snapshots(study, label):
        # Alternate first format within a workflow. Each workflow has exactly seven of each.
        reverse = (index + int(hash_value([family, label])[:2], 16)) % 2
        order = ARMS[::-1] if reverse else ARMS
        row = dict(family=family, key=event["key"], day=event["day"], order=list(order),
                   original=event["request"], arms={})
        for arm in order:
            payload = request(body, arm)
            record = respond(family, event["key"], arm, payload)
            outcome = classify(record, state, event["day"], backup)
            row["arms"][arm] = dict(request=hash_value(payload), record=record, **outcome)
        data.append(row)
    return data


def verify(study, label, data):
    def submit(family, key, arm, payload):
        return lookup[(family, key)]["arms"][arm]["record"]
    try:
        lookup = {(r["family"], r["key"]): r for r in data}
        actual = experiment(study, label, submit)
    except (KeyError, TypeError) as exc:
        raise ValueError("incomplete paired response archive") from exc
    if canonical(actual) != canonical(data):
        raise ValueError("unverifiable paired response archive")


def describe(rows):
    def counts(subset):
        report = {}
        for arm in ARMS:
            replies = [r["arms"][arm] for r in subset]
            report[arm] = dict(
                categories=dict(Counter(a["category"] for a in replies)),
                accepted=sum(a["valid"] for a in replies),
                edits=sum(bool(a["edits"]) for a in replies),
                tokens=sum(a["record"]["usage"]["completion_tokens"] for a in replies))
        transitions = Counter("".join(str(int(r["arms"][a]["valid"])) for a in ARMS) for r in subset)
        report.update(n=len(subset), improved=transitions["01"], worsened=transitions["10"],
                      both=transitions["11"], neither=transitions["00"])
        return report

    return dict(overall=counts(rows), families={f: counts([r for r in rows if r["family"] == f])
                                               for f in sorted({r["family"] for r in rows})})


def analysis(rows, historical):
    """All branch decisions, with descriptive checks for duplicated inputs and run drift."""
    result = describe(rows)
    unique, agreement, errors = {}, Counter(), {arm: Counter() for arm in ARMS}
    original = {(f, e["key"]): e["record"] for f, events in historical["logs"].items() for e in events}
    equal_tokens = 0
    for r in rows:
        unique.setdefault(r["original"], r)
        past = original[r["family"], r["key"]]
        for arm in ARMS:
            reply = r["arms"][arm]
            if reply["error"]:
                errors[arm][reply["error"]] += 1
            agreement[arm] += all(reply["record"][k] == past[k] for k in ("content", "finish"))
        equal_tokens += len({r["arms"][a]["record"]["usage"]["prompt_tokens"] for a in ARMS}) == 1

    def delta(counts):
        return (counts["improved"] - counts["worsened"]) / counts["n"]
    omitted = {f: delta(describe([r for r in rows if r["family"] != f])["overall"])
               for f in result["families"]}
    return dict(**result, delta=delta(result["overall"]), first=describe(list(unique.values()))["overall"],
                leave_one_out=omitted, equal_prompt_lengths=equal_tokens, matches=dict(agreement),
                errors={a: dict(c) for a, c in errors.items()})
