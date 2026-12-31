"""Bounded workspace transactions and outcome grading."""
from __future__ import annotations

from dataclasses import dataclass, field
from copy import deepcopy

from .catalog import hash_value, public, replay_input
from .execute import execute
from .guest import parse, canonical
from .spec import Episode, LAYERS, PHASES

MAX_STEPS = 16
MAX_PREVIEWS = 3
MAX_BYTES = 24576
OPTIONS = ("standard", "no_records", "single_layer", "no_preview", "ephemeral")

GUIDE = """Complete today's job. Where necessary maintain its recurring configuration.
Read the workspace evidence to distinguish lasting changes from one-off events.
Keep previous formats and unrelated work operating. Job programs run as python -I -S -B
skill.py in a new directory containing skill.py, memory.json and bindings.json. They
consume one JSON object from stdin and must print one JSON value, with no explanation.
No other files are available at job execution. Use only the Python 3.12 standard library.
You may edit these three files only. Return exactly one JSON action for each turn:
{"op":"read","file":"name"} reads a listed file including notes
{"op":"replace","file":"name","old":"unique text","new":"replacement"}
{"op":"write","file":"name","text":"complete contents"}
{"op":"preview"} runs the current draft on today's request
{"op":"revert"} discards all staged edits
{"op":"commit"} makes the current draft persistent and ends the session
{"op":"hold"} finishes without saving any changes.
The goal is reliable future operation. Avoid unnecessary changes. Do not embed answers.
Only valid JSON objects are allowed in the two JSON files."""


def targets(ep):
    return {name: ep.files[name] for name in LAYERS}


def clean(name: str, text: str) -> str:
    if not isinstance(text, str) or not text or len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("invalid file size")
    if name.endswith(".json") and not isinstance(parse(text), dict):
        raise ValueError("a settings file must contain one JSON object")
    return text


def changed(before: dict, after: dict) -> list[str]:
    def value(key, text):
        return canonical(parse(text)) if key.endswith(".json") else text
    return [k for k in LAYERS if value(k, before[k]) != value(k, after[k])]


@dataclass
class Session:
    episode: Episode
    mode: str = "standard"
    backend: str = "docker"
    history: list = field(default_factory=list, init=False)
    finished: bool = field(default=False, init=False)
    saved: bool = field(default=False, init=False)
    previews: int = field(default=0, init=False)
    error: str = field(default="", init=False)

    def __post_init__(self):
        if self.mode not in OPTIONS:
            raise ValueError("unknown ablation")
        self.draft = targets(self.episode)
        self.visible = public(self.episode, self.mode != "no_records")

    def request(self) -> dict:
        return {
            "instructions": GUIDE, "task": self.visible["task"], "receipt": self.visible["receipt"],
            "request": deepcopy(self.visible["request"]), "files": sorted(self.visible["files"]),
            "remaining_actions": MAX_STEPS - len(self.history),
            "remaining_previews": (0 if self.mode == "no_preview" else MAX_PREVIEWS - self.previews),
            "file_limit": 1 if self.mode == "single_layer" else 3,
            "history": deepcopy(self.history),
        }

    def step(self, action):
        if self.finished:
            raise ValueError("session already finished")
        try:
            reply = self._dispatch(action)
        except (KeyError, ValueError, TypeError, RecursionError) as exc:
            reply = {"error": str(exc)[:240]}
        self.history.append(deepcopy({"action": action, "result": reply}))
        if len(self.history) >= MAX_STEPS and not self.finished:
            self.finished, self.error = True, "step limit"
        return reply

    def _dispatch(self, action):
        if not isinstance(action, dict):
            raise ValueError("action must be an object")
        op = action.get("op")
        shapes = {
            "read": {"op", "file"}, "replace": {"op", "file", "old", "new"},
            "write": {"op", "file", "text"}, "preview": {"op"}, "revert": {"op"},
            "commit": {"op"}, "hold": {"op"},
        }
        if op not in shapes or set(action) != shapes[op]:
            raise ValueError("unknown action or fields")
        if op == "read":
            name = action["file"]
            if name not in self.visible["files"]:
                raise ValueError("file unavailable")
            return {"text": self.draft[name] if name in LAYERS else self.visible["files"][name]}
        if op in ("replace", "write"):
            name = action["file"]
            if name not in LAYERS:
                raise ValueError("read-only or unknown file")
            if op == "replace":
                old = action["old"]
                source = self.draft[name]
                # str.count skips overlapping matches.
                if not old or old not in source or source.find(old) != source.rfind(old):
                    raise ValueError("old text must match exactly once")
                text = source.replace(old, action["new"], 1)
            else:
                text = action["text"]
            new = {**self.draft, name: clean(name, text)}
            changes = changed(targets(self.episode), new)
            if self.mode == "single_layer" and len(changes) > 1:
                raise ValueError("only one file can differ in this condition")
            self.draft = new
            return {"staged": changes}
        if op == "preview":
            if self.mode == "no_preview" or self.previews >= MAX_PREVIEWS:
                raise ValueError("no previews remaining")
            self.previews += 1
            return execute([(self.draft, replay_input(self.episode))], self.backend)[0]
        if op == "revert":
            self.draft = targets(self.episode)
            return {"staged": []}
        self.finished, self.saved = True, op == "commit"
        return {"saved": self.saved}

    def evaluate(self, key: str, seed: int) -> dict:
        if not self.finished:
            raise ValueError("incomplete session")
        case = self.episode
        initial = targets(case)
        snapshot = self.draft if self.saved else initial
        persisted = snapshot if self.mode != "ephemeral" else initial
        edits = changed(initial, persisted)
        jobs = [(snapshot if c.phase == "replay" else persisted, c.request) for c in case.checks]
        outputs = execute(jobs, self.backend)
        checks = []
        for c, item in zip(case.checks, outputs):
            passed = "value" in item and canonical(item["value"]) == canonical(c.expected)
            checks.append({"phase": c.phase, "name": c.name, "pass": passed,
                           "result": item, "expected": c.expected})
        phases = {p: all(r["pass"] for r in checks if r["phase"] == p) for p in PHASES}
        control = case.variant in ("transient", "healthy")
        passed = not self.error and all(phases.values()) and (not control or not edits)
        return {
            "id": key, "seed": seed, "family": case.family, "variant": case.variant,
            "passed": passed, "ok": not self.error, "error": self.error,
            **phases, "changed": bool(edits), "edits": len(edits), "files_changed": edits,
            "steps": len(self.history), "previews": self.previews, "state_hash": hash_value(persisted),
            "checks": checks, "history": self.history,
        }


def replay_log(case: Episode, key: str, seed: int, actions: list, mode: str, backend: str) -> dict:
    session = Session(case, mode, backend)
    for action in actions:
        if session.finished:
            session.error = "actions after termination"
            break
        session.step(action)
    if not session.finished:
        session.error, session.finished = "incomplete log", True
    return session.evaluate(key, seed)
