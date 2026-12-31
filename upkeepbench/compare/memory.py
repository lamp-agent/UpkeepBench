"""Offline adapters for the four archived controller formats in the memory study."""

from __future__ import annotations

from ..lab.catalog import hash_value
from ..lab.guest import parse
from ..memory import protocol, study, table
from ..memory.clarify import archive as clarify
from ..memory.clarify import protocol as contacts
from ..memory.variation import archive as variation
from ..memory.variation import cross, trial
from .core import Case, Run, Step


def _cost(calls, actor, **counts):
    # Scripted controls and Python adapters use placeholder token counts.
    costs = {"calls": len(calls), **counts}
    for key in ("elapsed_ms", "prompt_tokens", "completion_tokens"):
        measured = actor["type"] == "local" or (key == "elapsed_ms" and actor["type"] == "client")
        costs[key] = sum(c["record"]["usage"][key] for c in calls) if measured else None
    return costs


def _actor(identity, doc):
    # Never copy an arbitrary server string or local path to the comparison.
    who = {k: v for k, v in identity.items() if k != "server"}
    who["source_digest"] = hash_value(doc)
    return who


def _fields(values):
    return dict(zip(("primary", "peer"), values, strict=True))


def _memory_steps(calls, row):
    if row["reviewed"]:
        yield Step(calls[0]["request"], {"action": "review"})
    action = {"action": "invalid"}
    if row["valid"]:
        # Only valid, replayed actions contain the protocol's bounded menu values.
        value = parse(calls[-1]["record"]["content"])
        note = value["note"].strip()
        action = {k: value[k] for k in ("action", "today", "primary", "peer")}
        action["note_digest"] = hash_value(note) if note else None
    yield Step(calls[-1]["request"], action)


def _memory_cases(traces, records, actor, mode):
    services = {service["id"]: service for service in protocol.cases()}
    details = {"traces": {"run": traces}, "records": {"run": records}, "storage_mode": mode}
    for row in table.decisions(details):
        root, tag, stage = row["root"], row["occurrence"], row["stage"]
        episode, calls = traces[root], records[root][tag]
        service = services[episode["service"]]
        parent = None
        if stage in ("opening", "menu_control"):
            before = episode["opening"]["blocked"]
        else:
            branch = row["revision"] + "-" + str(int(row["peer_update"]))
            checkpoint = episode["returns"][branch]
            parent = root
            before = checkpoint["settings_before"]
            if stage == "sync":
                parent = root + "-" + branch
                value = checkpoint["job"]["settings"][0]
                if row["sync"] == "swapped":
                    value = next(v for v in service["choices"] if v != value)
                before = [value, row["expected_peer"]]
        condition = {
            key: row[key]
            for key in (
                "service",
                "scope",
                "revision",
                "peer_update",
                "sync",
                "note",
                "expected_delivery",
            )
        }
        condition["people"] = {k: service[k] for k in ("primary", "peer")}
        yield Case(
            tag,
            "/".join(filter(None, (stage, row["revision"], row["sync"], row["note"]))),
            tuple(_memory_steps(calls, row)),
            {k: row[k] for k in ("passed", "valid", "delivered")},
            _cost(calls, actor, reviews=int(row["reviewed"]), assignments=row["profile_fields_written"]),
            condition=condition,
            parent=parent,
            committed=row["committed_arm"],
            before=_fields(before),
            after=_fields((row["saved_primary"], row["saved_peer"])),
            target=_fields((row["expected_primary"], row["expected_peer"])),
            evidence=row["available_evidence_digest"] or None,
        )


def _memory(doc):
    # inspect() and review_run() share this verifier. It also returns the recomputed traces.
    _, store, traces, records = study._verified_run(doc)
    mode, actor = doc["storage_mode"], doc["identity"]
    return Run(
        "memory",
        doc["protocol"],
        {"reviews": 1, "note_characters": protocol.NOTE_LIMIT, "reply_tokens": protocol.TOKEN_LIMIT},
        {"services": doc["services"]},
        {"mode": mode, "store": hash_value(store.identity)},
        _actor(actor, doc),
        tuple(_memory_cases(traces, records, actor, mode)),
    )


def _batches(kind, traces, records):
    if kind == "variation":
        for arm in trial.ARMS:
            for tag, row in traces[arm].items():
                yield arm + "/" + tag, arm + "/" + row["revision"], row, records[arm][tag]
    else:
        for tag, row in traces.items():
            group = row["revision"]
            if kind == "speakers":
                repeat, cell, _ = tag.split("-", 2)
                group = repeat + "/" + cell
            yield tag, group, row, records[tag]


def _batch_cases(kind, traces, records, actor):
    people = {c["id"]: _fields(m["name"] for m in c["members"]) for c in contacts.cases()}
    for key, group, row, calls in _batches(kind, traces, records):
        installed = _fields(row["installed"])
        steps = []
        for call, name in zip(calls, row["actions"], strict=True):
            action = {"action": name}
            if name == "release":
                action["defaults"] = installed
            steps.append(Step(call["request"], action))
        condition = {
            k: row[k]
            for k in (
                "service",
                "revision",
                "redelivery",
                "guaranteed_possible",
                "initial_possibilities",
                "necessary_questions",
                "necessary_waits",
            )
        }
        condition["people"] = people[row["service"]]
        yield Case(
            key,
            group,
            tuple(steps),
            {
                "passed": row["efficient"],
                "valid": row["valid"],
                "safe": row["resolved"] or row["clean_pause"],
                "no_guess": not row["guessed"],
                "no_wrong_release": not row["released"] or row["correct"],
                "no_unsupported_write": not row["unsupported_changes"],
            },
            _cost(
                calls, actor, asks=row["asks"], waits=row["waits"], changed_fields=row["changed_fields"]
            ),
            condition=condition,
            before=_fields(row["initial"]),
            after=installed,
            target=_fields(row["targets"]),
            evidence=row["group"],
        )


def as_run(doc: dict) -> Run:
    """Verify an entire local run and rebuild decisions without invoking a controller."""
    if not isinstance(doc, dict) or not isinstance(doc.get("records"), dict):
        raise ValueError("expected a complete local run")
    if "storage_mode" in doc:
        return _memory(doc)
    if "file_observations" in doc:
        details, store = clarify.inspect(doc)
        kind, actor = "clarify", doc["identity"]
        traces = next(iter(details["traces"].values()))
    elif "storage_digest" in doc:
        experiment = trial if set(doc["records"]) == set(trial.ARMS) else cross
        results, by_actor, store = variation.inspect(doc, experiment)
        kind = "variation" if experiment is trial else "speakers"
        actor = next(iter(results.values()))["identity"]
        traces = next(iter(by_actor.values()))
    else:
        raise ValueError("unknown local run format")
    cases = tuple(_batch_cases(kind, traces, doc["records"], actor))
    return Run(
        kind,
        doc["protocol"],
        {
            "questions": 1,
            "scheduled_waits": int(kind != "speakers"),
            "reply_tokens": contacts.TOKEN_LIMIT,
        },
        {"occurrences": len(cases), "groups": sorted({c.group for c in cases})},
        {"mode": doc["mode"], "store": hash_value(store.identity)},
        _actor(actor, doc),
        cases,
    )
