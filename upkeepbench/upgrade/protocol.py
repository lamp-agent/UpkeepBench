"""Balanced independent maintenance decisions. Only messages go to the agent."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json

from ..field.engine import State, transact
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..lab.session import changed
from .audit import fixtures
from .spec import Migration
from .wheels import PAIRS, WHEELS

VERSION = "upgrade-0.4-dev1"
GUIDE = """Maintain a working personal assistant across library and owner changes.
You have one transaction now. skill.py reads JSON from stdin and prints JSON in a fresh
Python 3.12 process. Only the named library with its dependencies, standard library and
shown files are available. Do not embed sample answers. Keep other users working.
When a library is upgraded the same files must also work if it rolls back tomorrow.
Apply approved preferences by updating both JSON settings files in place, preserving
their structure and all unrelated keys. With no change to library or settings, do nothing.
Return just a JSON object {"actions":[]} to keep all files or include up to eight edits in
the actions array. Each edit is one of these two object formats:
{"op":"replace","file":"skill.py","old":"exact unique text","new":"new text"}
{"op":"write","file":"memory.json","text":"complete replacement file contents"}
Both formats work on any shown file. Edits apply in order and save automatically.
Do not include notes, commit operations, explanations, or extra keys."""


@dataclass(frozen=True)
class Job:
    seed: int
    scenario: Migration
    upgrade: bool
    switch: bool

    @property
    def key(self):
        return f"{self.scenario.name}-{self.seed}-{int(self.upgrade)}{int(self.switch)}"

    @property
    def probes(self):
        return self.scenario.switched if self.switch else self.scenario.active

    @property
    def target(self):
        s = self.scenario
        return {**s.files, **(s.alternate if self.switch else {}),
                "skill.py": s.repair if self.upgrade else s.files["skill.py"]}

    def messages(self):
        s = self.scenario
        old, new = PAIRS[s.name]
        version = (f"Upgraded from {old} to {new}. " + s.bulletin if self.upgrade
                   else f"Unchanged at {old}.")
        settings = s.settings_notice if self.switch else "No change. Keep the saved settings."
        example = dict(self.probes[0].request)
        if "xlsx" in example:
            example["xlsx"] = f"<{len(example['xlsx'])} base64 characters omitted>"
        files = "\n".join(f"--- {name} ---\n{s.files[name]}" for name in sorted(s.files))
        user = (f"Recurring job\n{s.task}\nLibrary today\n{version}\n"
                f"Owner's decision, effective now\n{settings}\n"
                f"Example input\n{canonical(example)}\nTarget output\n{canonical(self.probes[0].expected)}"
                f"\nCurrent installation\n{files}")
        return [{"role": "system", "content": GUIDE}, {"role": "user", "content": user}]

    def body(self):
        return dict(model="local-qwen", messages=self.messages(), stream=False, temperature=0,
                    seed=42, max_tokens=1536, response_format={"type": "json_object"})

    def record(self, content, finish="stop", usage=None):
        return dict(id=self.key, request=hash_value(self.body()), content=content,
                    finish=finish, usage={} if usage is None else usage)

    def control(self, policy):
        if policy not in ("hold", "reference"):
            raise ValueError("unknown policy")
        edits = [] if policy == "hold" else [
            dict(op="write", file=k, text=self.target[k]) for k in changed(self.scenario.files, self.target)]
        return self.record(json.dumps({"actions": edits}))

    def apply(self, response):
        state = State(dict(self.scenario.files))
        if response["finish"] != "stop":
            return state.files, "incomplete generation"
        try:
            candidate = parse(response["content"])
            if not isinstance(candidate, dict) or set(candidate) != {"actions"}:
                return state.files, "invalid action envelope"
            error = transact(state, 1, {**candidate, "note": ""}, "no_snapshots")
            return state.files, error
        except (ValueError, TypeError, RecursionError):
            return state.files, "invalid JSON"


def panel(**kwargs):
    return [Job(seed, s, u, t) for seed, s in fixtures(**kwargs)
            for u in (False, True) for t in (False, True)]


def manifest(jobs):
    return dict(version=VERSION, wheel_lock=hash_value(WHEELS),
                fixtures={f"{j.scenario.name}-{j.seed}": hash_value(asdict(j.scenario)) for j in jobs},
                requests={j.key: hash_value(j.body()) for j in jobs})


def check_records(jobs, records, *, partial=False):
    if not isinstance(records, list) or len(records) > len(jobs) or not partial and len(records) != len(jobs):
        raise ValueError("wrong number of responses")
    for job, row in zip(jobs, records):
        if (not isinstance(row, dict) or set(row) != {"id", "request", "content", "finish", "usage"}
                or row["id"] != job.key or row["request"] != hash_value(job.body())
                or not isinstance(row["usage"], dict)
                or row["content"] is not None and not isinstance(row["content"], str)
                or not isinstance(row["finish"], str)
                or type(row["usage"].get("completion_tokens", 0)) is not int
                or not 0 <= row["usage"].get("completion_tokens", 0) <= 1536):
            raise ValueError(f"invalid or misaligned record for {job.key}")
