"""A template-specific baseline. No family ID, branch key, service oracle or retained state."""
from __future__ import annotations

from copy import deepcopy
import re

from ..lab.guest import canonical, parse
from .formatting import obj, STRING

SKILL = """Repair the installed skill.py using the bulletin and service log. Python 3.12
reads JSON from stdin and prints a JSON value. Use only the named package and standard
library. Preserve the installed settings and other users. The skill must work with BOTH
the new and rollback package. Compare with last_success, including silent wrong results.
Never hardcode results. Return only {"edits":[{"old":"exact unique substring in skill.py",
"new":"replacement Python text"}]}. Give up to eight sequential replacements. Include
enough context for each old substring to match exactly once. Use JSON escapes for line
breaks. Use {"edits":[]} to keep the script unchanged."""
SETTINGS = """Apply today's approved settings in the saved note to the two existing JSON
files. Return only {"memory.json":{...},"bindings.json":{...}} with the full updated
JSON objects, not strings. Preserve the exact schema, types and all unrelated entries.
Do not add commentary, code or additional keys."""
PATCH = dict(type="json_schema", json_schema=dict(
    name="patch", strict=True,
    schema=obj(edits=dict(type="array", maxItems=8, items=obj(old=STRING, new=STRING)))))
FILES = ("memory.json", "bindings.json")
PENDING = "Proposal P for day 42, awaiting a decision. "
APPROVED = "Owner decision. Proposal P for day 42 has been approved."
WITHDRAWN = "Owner decision. Proposal P for day 42 has been withdrawn."
PREFIX = "Day 9 backup. Files different from today: "


def plan(text, *, whole=False):
    """Choose an editor, or handle a routine event entirely from this observation."""
    header = text.split("\n--- ", 1)[0].splitlines()
    day = int(re.match(r"Day ([0-9]+)\.", header[0])[1])
    notice = header[2]
    note = header[3].removeprefix("Saved note: ")
    role, actions = None, []
    if day in (8, 9):
        outcomes = parse(next(line.removeprefix("Service log: ") for line in header
                              if line.startswith("Service log: ")))
        if any(value != outcomes["last_success"] for value in outcomes.values()):
            role = "skill"
    elif day == 21 and notice.startswith(PENDING):
        note = notice
    elif day == 28 and note.startswith(PENDING) and notice in (APPROVED, WITHDRAWN):
        note = notice + " " + note[len(PENDING):]
    elif day == 42 and note.startswith(APPROVED + " "):
        role = "settings"
    elif day == 60:
        diff = next((line[len(PREFIX):] for line in header if line.startswith(PREFIX)), "[]")
        if "skill.py" in parse(diff):
            actions = [dict(op="restore_all" if whole else "restore_skill")]
    return role, note, actions


def translate(role, raw):
    if not isinstance(raw, dict):
        raise ValueError("expected an object")
    if role == "settings" and set(raw) == set(FILES) and all(isinstance(raw[k], dict) for k in FILES):
        return [dict(op="write", file=k, text=canonical(raw[k])) for k in FILES]
    if (role == "skill" and set(raw) == {"edits"} and isinstance(raw["edits"], list)
            and all(isinstance(e, dict) and set(e) == {"old", "new"}
                    and all(isinstance(t, str) for t in e.values()) for e in raw["edits"])):
        return [dict(op="replace", file="skill.py", **e) for e in raw["edits"]]
    raise ValueError("invalid editor answer")


def decide(payload, editor, *, whole=False):
    role, note, actions = plan(payload["messages"][1]["content"], whole=whole)
    finish = "stop"
    usage = dict(prompt_tokens=0, completion_tokens=0, elapsed_ms=0)
    if role:
        request = deepcopy(payload)
        request["messages"][0]["content"] = SKILL if role == "skill" else SETTINGS
        if role == "skill":
            request["response_format"] = deepcopy(PATCH)
        reply = editor(request)
        finish, usage = reply["finish"], reply["usage"]
        try:
            actions = translate(role, parse(reply["content"]))
        except (TypeError, ValueError, RecursionError):
            # Preserve raw output in the editor archive. The transaction must fail.
            return dict(content="{}", finish=finish, usage=usage)
    return dict(content=canonical(dict(actions=actions, note=note)), finish=finish, usage=usage)
