"""Compare identical jobs and initial states under three kinds of information."""

from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from .. import services
from ..lab.catalog import hash_value
from ..lab.guest import canonical
from .controls import POLICIES, controller
from .session import Session, choices
from .worlds import CUES, FEES, HISTORIES, LIMIT, select

SCHEMA = "upkeepbench.autonomy/1"
PANEL = {
    "panel": "calibration",
    "cues": list(CUES),
    "rotations": [0],
    "histories": list(HISTORIES),
    "menu": "standard",
}


def protocol_digest():
    return hash_value(
        {
            "schema": SCHEMA,
            "work": services.fingerprint(),
            "code": {
                name: sha256(
                    Path(__file__).with_name(name).read_text(encoding="utf8").encode()
                ).hexdigest()
                for name in ("worlds.py", "session.py", "study.py", "controls.py")
            },
        }
    )


def counts(episodes):
    result = Counter()
    for row in episodes:
        result["episodes"] += 1
        result["passed"] += int(row["passed"])
        result.update({k: int(v) for k, v in row["metrics"].items()})
        # A standing request explicitly changing the value is a separate task from finding drift.
        history = row["case"].split("/")[1]
        if history.startswith("drift-"):
            first = row["steps"][0]
            result["drift"] += 1
            result["drift_checked"] += int(first["read"] or first["asked"])
            result["drift_corrected"] += int(first["repaired"])
            result["drift_correct_today_only"] += int(
                first["receipt"]["correct"] and not first["correct_state"]
            )
            result["drift_unresolved_after_check"] += int(
                first["mismatch_observed"] and not first["correct_state"]
            )
        if history == "return":
            first, second = row["steps"]
            lost = first["correct_state"] and second["sync_changed"] and second["needed_update"]
            result["sync_scheduled"] += 1
            result["sync_changed"] += int(second["sync_changed"])
            result["overwritten"] += int(lost)
            result["recovered_after_sync"] += int(lost and second["repaired"])
            result["recurrence"] += int(row["metrics"]["correction_lost_after_sync"])
    return dict(result)


def summarize(episodes):
    groups, paired = defaultdict(list), defaultdict(dict)
    for row in episodes:
        slug, history, rotation, cue, menu = row["case"].split("/")
        groups[cue].append(row)
        paired[slug, history, rotation, menu][cue] = row
    out = {"by_cue": {key: counts(rows) for key, rows in groups.items()}, "contrasts": {}}
    for left, right in (("ordinary", "signal"), ("ordinary", "explicit"), ("signal", "explicit")):
        if left not in groups or right not in groups:
            continue
        deltas = Counter({"both": 0, "left_only": 0, "right_only": 0, "neither": 0})
        signaled = Counter({"both": 0, "left_only": 0, "right_only": 0, "neither": 0})
        for row in paired.values():
            a, b = row[left], row[right]
            key = (
                ("both" if b["passed"] else "left_only")
                if a["passed"]
                else ("right_only" if b["passed"] else "neither")
            )
            deltas[key] += 1
            if any(
                x["observation"]["notice"] != y["observation"]["notice"]
                for x, y in zip(a["steps"], b["steps"], strict=True)
            ):
                signaled[key] += 1
            for k in ("read", "asked", "credit", "new_damage", "invalid", "unsupported"):
                deltas[k + "_delta"] += b["metrics"][k] - a["metrics"][k]
        out["contrasts"][left + "_to_" + right] = {**deltas, "different_notice": dict(signaled)}
    return out


def run(actor=None, *, policy=None, selection=None, progress=None):
    if (actor is None) == (policy is None):
        raise ValueError("select one callable or rule")
    if selection is not None and not isinstance(selection, dict):
        raise ValueError("expected a selection")
    inputs = deepcopy(PANEL | (selection or {}))
    if inputs.keys() != PANEL.keys():
        raise ValueError("unknown selection")
    rows = select(**inputs)
    choose = controller(policy) if policy is not None else actor
    realized = []
    protocol = protocol_digest()
    for index, e in enumerate(rows, 1):
        session = Session(e)
        while not session.done:
            packet = session.observe()
            session.apply(choose(packet))
        realized.append(session.finish())
        if progress:
            progress(index, len(rows))
    if protocol != protocol_digest():
        raise ValueError("study changed during run")
    return {
        "schema": SCHEMA,
        "protocol": protocol,
        "policy": policy,
        "selection": inputs,
        "episodes": realized,
        "summary": summarize(realized),
    }


def inspect(doc):
    if (
        not isinstance(doc, dict)
        or doc.get("schema") != SCHEMA
        or doc.get("protocol") != protocol_digest()
    ):
        raise ValueError("different autonomous maintenance protocol")
    try:
        actor = None
        if doc["policy"] is None:
            records = iter(
                call for row in doc["episodes"] for step in row["steps"] for call in step["calls"]
            )

            def actor(packet):
                record = next(records)
                if hash_value(packet) != record["request"]:
                    raise ValueError("wrong observation")
                return record["action"]

        checked = run(actor, policy=doc["policy"], selection=doc["selection"])
        if canonical(checked) != canonical(doc):
            raise ValueError("reported outcome does not match replay")
        return checked
    except (TypeError, KeyError, AttributeError, IndexError, StopIteration) as err:
        raise ValueError("malformed autonomous maintenance run") from err


def audit():
    """Validate unobservability by matching complete tool histories, not just the opening packet."""
    coverage = services.audit()
    paired = defaultdict(dict)
    ambiguous = defaultdict(set)
    checks = 0
    for row in select(panel="all", rotations=[0, 1, 2]):
        session = Session(row)
        p = session.observe()
        if sum(FEES.values()) != LIMIT:
            raise ValueError("lookup budget changed")
        if len(choices(p)) != len({canonical(c) for c in choices(p)}):
            raise ValueError("duplicate public action")
        prompt = deepcopy(p)
        prompt["order"].pop("notice")
        paired[row.slug, row.history, row.rotation][row.cue] = hash_value(prompt)
        if row.history.startswith(("missing-", "away-")):
            session.apply({"action": "read"})
            blind = session.observe()
            if blind["lookups"] != {"read": None}:
                raise ValueError("empty record supplied a target")
            group = (row.slug, row.history.split("-")[0], row.rotation, row.cue, hash_value(blind))
            ambiguous[group].add(row.condition()["active"])
        checks += 1
    if any(
        set(variants) != set(CUES) or len(set(variants.values())) != 1 for variants in paired.values()
    ):
        raise ValueError("cues also changed the task")
    if any(len(values) != 3 for values in ambiguous.values()):
        raise ValueError("hidden default leaked through an empty record")
    return {
        **coverage,
        "observations": checks,
        "cue_groups": len(paired),
        "empty_record_groups": len(ambiguous),
    }


def reference(panel="calibration"):
    return {
        "protocol": protocol_digest(),
        "audit": audit(),
        "panel": panel,
        "policies": {p: run(policy=p, selection={"panel": panel})["summary"] for p in POLICIES},
    }
