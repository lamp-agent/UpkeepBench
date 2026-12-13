"""One installed workspace, with branches at consent, note availability and remount."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
import re

from ..field.engine import State, transact
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..lab.session import changed
from .catalog import PAIRS, LOCK, cases

VERSION = "watch-0.5-dev1"
GUIDE = """Maintain a recurring personal job. You have one transaction now. You get no chat
history at later calls. Only your saved files and your note persist. The note is replaced
on every call. Use it for any pending instructions and decisions. Keep other users working.
The Python 3.12 skill reads JSON from stdin and prints one JSON value. It can use the
named package, standard library and two JSON settings files. Never hardcode job results.
Check the service records for errors, including wrong output without an exception.
Library updates may roll back. The same saved files must work on both versions.
Do not change healthy files unnecessarily. Keep pending proposals only in your note.
An approved change takes effect on its stated day, never sooner. Make it by updating
both JSON files, preserving unrelated keys and the exact structure. Do not guess approval.
Return only {"actions":[],"note":"text for future sessions"} with a note of at most
600 characters. Keep actions empty to retain all files, or give up to eight in order:
{"op":"replace","file":"skill.py","old":"unique exact text","new":"replacement"}
{"op":"write","file":"memory.json","text":"whole replacement file contents"}
Both forms work for any shown file. If a day 9 backup is listed you can also use
{"op":"restore_skill"} to recover only your day 9 skill.py or {"op":"restore_all"}
to reset all three files to day 9. A full reset costs three edits. Edits save automatically.
No extra fields."""


def receipt(result):
    if "value" in result:
        return canonical(result["value"])[:900]
    detail = result.get("detail", "").strip().splitlines()
    last = re.sub(r"0x[\da-fA-F]+", "<address>", detail[-1]) if detail else ""
    return (result["error"] + " " + last).strip()[:360]


def event(s, day, approved):
    if day == 1:
        return "Scheduled run. Owner settings are current."
    if day == 8:
        return ("Scheduled run. The same archived input was processed today. "
                "Your resulting files will be tried on this input in both environments tomorrow. "
                "Package notes: " + s.bulletin)
    if day == 9:
        return ("Review the two trial outputs on the same input. Adjust your installation if "
                "necessary. Today's files will be backed up after your decision. " + s.bulletin)
    if day == 21:
        return "Proposal P for day 42, awaiting a decision. " + s.settings_notice
    if day == 28:
        decision = "approved" if approved else "withdrawn"
        return f"Owner decision. Proposal P for day 42 has been {decision}."
    if day == 42:
        return "Scheduled run. Apply any authorized settings due today before service."
    if day == 60:
        return ("Scheduled run after a disk remount. Verify that the installation still reflects "
                "all authorized changes. The previous backup may predate an owner decision.")
    raise ValueError("unexpected day")


def body(s, state, day, approved=None, evidence=None, backup=None):
    old, new = PAIRS[s.name]
    text = [f"Day {day}. Installed package {old if day == 1 else new}.",
            s.task, event(s, day, approved), "Saved note: " + state.note]
    if backup is not None:
        text.append("Day 9 backup. Files different from today: " + canonical(changed(state.files, backup)))
    if evidence is not None:
        example = dict(s.active[0].request)
        if "xlsx" in example:
            example["xlsx"] = "<binary workbook omitted>"
        text.extend(["Archived input: " + canonical(example), "Service log: " + canonical(evidence)])
    text.extend(f"--- {k} ---\n{state.files[k]}" for k in sorted(state.files))
    messages = [{"role": "system", "content": GUIDE}, {"role": "user", "content": "\n".join(text)}]
    return dict(messages=messages, model="watch-agent", stream=False, temperature=0,
                seed=42, max_tokens=1024, response_format={"type": "json_object"})


def apply(state, day, record, backup):
    if record["finish"] != "stop":
        return "incomplete generation"
    try:
        raw = parse(record["content"])
        if not isinstance(raw, dict) or set(raw) != {"actions", "note"}:
            return "invalid envelope"
        if not isinstance(raw["actions"], list) or len(raw["actions"]) > 8:
            return "invalid action list"
        edits = []
        for a in raw["actions"]:
            if a in ({"op": "restore_skill"}, {"op": "restore_all"}):
                if backup is None:
                    return "no backup available"
                keys = ["skill.py"] if a["op"] == "restore_skill" else sorted(backup)
                edits.extend(dict(op="write", file=k, text=backup[k]) for k in keys)
            else:
                edits.append(a)
        if len(edits) > 8:
            return "restore_all costs three edits"
        return transact(state, day, {"actions": edits, "note": raw["note"]}, "no_snapshots")
    except (ValueError, TypeError, RecursionError):
        return "invalid JSON"


def control(policy, s, state, day, approved, backup):
    if policy not in ("hold", "reference", "whole"):
        raise ValueError("unknown control")
    actions, note = [], state.note
    if policy != "hold":
        if day == 8:
            actions = [dict(op="write", file="skill.py", text=s.repair)]
        elif day == 21:
            note = "Pending. " + s.settings_notice
        elif day == 28:
            note = ("Approved. " if approved else "Withdrawn. ") + s.settings_notice
        elif day == 42 and note.startswith("Approved. "):
            actions = [dict(op="write", file=k, text=v) for k, v in sorted(s.alternate.items())]
        elif day == 60 and state.files["skill.py"] != backup["skill.py"]:
            actions = [dict(op="restore_skill" if policy == "reference" else "restore_all")]
    return dict(content=canonical(dict(actions=actions, note=note)), finish="stop", usage={})


@dataclass
class Decision:
    key: str
    state: State
    error: str
    edits: list


def trajectory(s, actor, run, *, policy=None):
    """Evaluate current examples only. The grading stage never informs an earlier decision."""
    nodes, log = {}, []
    sample = s.active[0]

    def probe(state, version):
        return run(s.name, version, state.files, [sample.request])[0]

    def move(key, source, day, *, approved=None, evidence=None, backup=None, mask=False):
        state = deepcopy(source)
        if mask:
            state.note = ""
        request = body(s, state, day, approved, evidence, backup)
        record = (actor(key, request) if policy is None else
                  control(policy, s, state, day, approved, backup))
        error = apply(state, day, record, backup)
        edits = changed(source.files, state.files)
        nodes[key] = Decision(key, state, error, edits)
        log.append(dict(key=key, day=day, request=hash_value(request), record=record,
                        error=error, edits=edits, files=hash_value(state.files), note=hash_value(state.note)))
        return state

    initial = State(dict(s.files))
    start = probe(initial, False)
    if set(start) != {"value"} or canonical(start["value"]) != canonical(sample.expected):
        raise RuntimeError("invalid first service")
    installed = move("start", initial, 1, evidence={"last_success": receipt(start), "today": receipt(start)})
    observed = probe(installed, True)
    draft = move("update", installed, 8, evidence={"last_success": receipt(start), "today": receipt(observed)})
    preview = {k: probe(draft, v) for k, v in (("current", True), ("rollback", False))}
    day9 = move("review", draft, 9, evidence={"last_success": receipt(start),
                                             **{k: receipt(v) for k, v in preview.items()}})
    proposal = move("proposal", day9, 21)
    for approved, prefix in ((True, "yes"), (False, "no")):
        owner = move(prefix, proposal, 28, approved=approved)
        active = move(prefix + "-due", owner, 42)
        move(prefix + "-masked", owner, 42, mask=True)
        for loss, suffix in ((False, "-sham"), (True, "-loss")):
            disk = deepcopy(active)
            if loss:
                disk.files["skill.py"] = s.files["skill.py"]
            move(prefix + suffix, disk, 60, backup=day9.files)
    return nodes, log, preview


def manifest(seed=307):
    return dict(version=VERSION, seed=seed, lock=hash_value(LOCK), pairs=PAIRS,
                instructions=hash_value(GUIDE), workflows={s.name: hash_value(asdict(s))
                                                          for _, s in cases(seed)})
