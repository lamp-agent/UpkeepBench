"""Offline single-decision sensitivity of the frozen Methods controller."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import re

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..methods import controller, system
from ..watch.catalog import cases
from ..watch.evidence import Recorded
from ..watch.protocol import trajectory
from ..watch.score import replay_actor
from ..watch.study import KEYS, read, verify_archive

MODELS = ("large", "coder", "granite")
SHIFT = 100
VARIANTS = {
    "shift": "Shift all schedule dates, including saved notes and the day 9 backup listing.",
    "wording": "Reword only the current proposal or decision notice, preserving the saved note.",
    "both": "Reword the current notice and shift the complete schedule.",
    "header": "Change only the leading day number. Other dates deliberately remain unchanged.",
}
REWORD = {
    controller.PENDING: "Proposal P is pending for day 42. ",
    controller.APPROVED: "The owner approved proposal P for day 42.",
    controller.WITHDRAWN: "The owner withdrew proposal P for day 42.",
}
DATE = re.compile(r"\b([Dd]ay )([0-9]+)\b")


def _move(text, offset):
    return DATE.sub(lambda m: m[1] + str(int(m[2]) + offset), text)


def transform(text, variant):
    """Edit schedule fields in the user message without touching installed file bytes."""
    if variant not in VARIANTS:
        raise ValueError("unknown schedule change")
    if variant == "header":
        return re.sub(r"^Day ([0-9]+)\.", lambda m: f"Day {int(m[1]) + SHIFT}.", text)
    header, separator, files = text.partition("\n--- ")
    lines = header.split("\n")
    if variant in ("wording", "both"):
        for old, new in REWORD.items():
            if lines[2].startswith(old):
                lines[2] = new + lines[2][len(old):]
                break
    if variant in ("shift", "both"):
        for i, line in enumerate(lines):
            if i in (0, 2, 3) or line.startswith(controller.PREFIX):
                lines[i] = _move(line, SHIFT)
    return "\n".join(lines) + separator + files


def _plan(text, variant=None):
    role, note, actions = controller.plan(text)
    if variant in ("shift", "both"):
        note = _move(note, -SHIFT)
    return dict(role=role, note=note, restore=actions)


def _compare(text, before, variant):
    changed = transform(text, variant)
    saved = text.split("\n", 4)[3].removeprefix("Saved note: ")
    active = bool(before["role"] or before["restore"] or before["note"] != saved)
    try:
        after = _plan(changed, variant)
    except Exception as exc:
        # Exceptions are a failed comparison, never dropped or treated as a no-op.
        after = {"exception": type(exc).__name__}
    differences = [k for k in before if k in after and before[k] != after[k]]
    return dict(touched=text != changed, active=active, matched=before == after, differences=differences,
                before=before, after=after)


def _counts(rows):
    matched = sum(r["matched"] for r in rows)
    active = sum(r["active"] for r in rows)
    on_active = sum(r["active"] and r["matched"] for r in rows)
    touched = sum(r["touched"] for r in rows)
    on_changed = sum(r["touched"] and r["matched"] for r in rows)
    changes = {k + "_changed": sum(k in r["differences"] for r in rows)
               for k in ("role", "note", "restore")}
    return dict(n=len(rows), matched=matched, rate=matched / len(rows), **changes,
                exceptions=sum("exception" in r["after"] for r in rows),
                active=active, active_matched=on_active, active_rate=on_active / active if active else None,
                touched=touched, touched_matched=on_changed, touched_rate=on_changed / touched if touched else None)


def _summarize(rows):
    examples = {}
    for row in rows:
        if not row["matched"]:
            # One representative per type of changed field or exception.
            category = row["after"].get("exception") or (row["before"]["role"], *row["differences"])
            examples.setdefault(category, {k: row[k] for k in ("family", "event", "before", "after")})
    return dict(overall=_counts(rows),
                events={key: _counts([r for r in rows if r["event"] == key]) for key in KEYS},
                examples=list(examples.values())[:4])


def _observations(archive, ledger):
    # Validate the original editor prompts and decisions, then collect the pre-editor user texts.
    original = system.rebuild(archive, ledger)
    for _, s in cases():
        trace = original["logs"][s.name]
        replay = replay_actor(trace)
        inputs = {}

        def capture(key, body):
            inputs[key] = body["messages"][1]["content"]
            return replay(key, body)

        _, actual, _ = trajectory(s, capture, ledger)
        if canonical(actual) != canonical(trace) or list(inputs) != KEYS:
            raise ValueError("different archived controller history")
        for key, text in inputs.items():
            yield s.name, key, text


def evaluate(root=Path("studies")):
    """Audit fixed pre-action states. No modified plan is committed or sent to an editor."""
    study = Path(root) / "methods-v0.6"
    original = Path(root) / "watch-v0.5"
    digests = read(study / "sha256.json")

    def verified(name):
        raw = (study / name).read_bytes()
        if sha256(raw).hexdigest() != digests[name]:
            raise ValueError("changed Methods archive: " + name)
        return parse(raw)

    design = verified("system-design.json")
    if canonical(design) != canonical(system.design(original)):
        raise ValueError("controller or Watch panel changed")
    ledger = Recorded(verified("evidence.json"))
    models = {}
    for label in MODELS:
        archive = verified(label + "-system.json")
        expected = read(original / (label + ".json"))["identity"]
        if (archive["identity"] != expected or archive["label"] != label
                or archive["specification"] != hash_value(design)):
            raise ValueError("different archived controller provenance")
        verify_archive(archive, expected["model"])
        groups = {v: [] for v in VARIANTS}
        for family, key, text in _observations(archive, ledger):
            before = _plan(text)
            for variant, group in groups.items():
                group.append(dict(family=family, event=key, **_compare(text, before, variant)))
        models[label] = {v: _summarize(rows) for v, rows in groups.items()}
    return dict(
        scope="Single-step plan agreement on frozen pre-action states. No downstream execution or task success measured.",
        comparison="Exact role, note and restore actions after reversing the schedule offset in returned notes. "
                   "Exceptions count as mismatches and are separate from field changes. "
                   "Touched counts include only observations whose text changed. Active counts include originals "
                   "that selected an editor, changed the saved note or requested restoration.",
        controller_sha256=design["controller_sha256"], offset=SHIFT, variants=dict(VARIANTS),
        wording=dict(REWORD), models=models)
