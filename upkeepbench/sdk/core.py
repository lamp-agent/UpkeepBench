"""Stable entry points over each study's own runner, artifact and verifier."""

from __future__ import annotations

from importlib import import_module
from importlib.util import find_spec
from pathlib import Path

from ..incidents.study import save
from ..lab.guest import parse
from .transport import DEFAULT_TIMEOUT, Process, callback, python_client

# Only these module names can be imported from a report. A partial distribution
# can expose later studies once their engines ship without changing old artifacts.
STUDIES = {
    "autonomy": ("upkeepbench.autonomy", "upkeepbench.autonomy/1", "selective"),
    "followup": ("upkeepbench.followup.study", "upkeepbench.followup/1", "once"),
    "skills": ("upkeepbench.skills", "upkeepbench.skills/0.18", "merge"),
    "environment": ("upkeepbench.environment", "upkeepbench.environment/1", "selective"),
    "joint": ("upkeepbench.joint", "upkeepbench.joint/1", "selective"),
}


def available():
    """Study names present in this package. Do not load their engines."""
    return tuple(name for name in STUDIES if (spec := find_spec(f"upkeepbench.{name}")) and spec.origin)


def _engine(name):
    if not isinstance(name, str) or name not in STUDIES:
        raise ValueError("choose a study from " + ", ".join(available()))
    module, schema, _ = STUDIES[name]
    try:
        engine = import_module(module)
    except ModuleNotFoundError as exc:
        raise ValueError(f"{name} is unavailable in this installation") from exc
    if getattr(engine, "SCHEMA", schema) != schema or not all(
        hasattr(engine, attr) for attr in ("run", "inspect", "POLICIES")
    ):
        raise ValueError(f"incompatible {name} engine")
    return engine


def _options(name, options):
    options = dict(options)
    if name == "autonomy":
        selection = options.pop("selection", {})
        if not isinstance(selection, dict) or options.keys() & selection.keys():
            raise ValueError("expected distinct autonomy selection fields")
        return {"selection": {**selection, **options}}

    out = {}
    if name in {"environment", "joint", "followup"} and "cold" in options:
        if type(options["cold"]) is not bool:
            raise ValueError("cold must be a boolean")
        out["cold"] = options.pop("cold")
    if name == "followup":
        cohort = options.pop("cohort", {})
        if not isinstance(cohort, dict) or options.keys() & cohort.keys():
            raise ValueError("expected distinct followup cohort fields")
        return {**out, "cohort": {**cohort, **options}}
    if options.keys() - {"cases"}:
        raise ValueError(f"unknown {name} selection")
    return {**out, **options}


def read(value):
    doc = parse(Path(value).read_bytes()) if isinstance(value, (str, Path)) else value
    if not isinstance(doc, dict):
        raise ValueError("expected a run document or a JSON path")
    return doc


def _new(path):
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"choose a new output path instead of {path}")
    return path


def write(path, text):
    target = _new(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf8", newline="\n") as stream:
        stream.write(text)
    return target


class Benchmark:
    """Run a study and replay its original evidence. External agents are trusted code."""

    def __init__(self, study="autonomy"):
        self._engine = _engine(study)
        self.name = study

    @property
    def policies(self):
        return tuple(self._engine.POLICIES)

    @classmethod
    def from_report(cls, report):
        schema = read(report).get("schema")
        for name, (_, expected, _) in STUDIES.items():
            if schema == expected:
                return cls(name)
        raise ValueError("unsupported report schema")

    def run(
        self, agent=None, *, policy=None, client=None, command=None, timeout=None, out=None, **options
    ):
        """Choose one callable, named rule, Python client or argv list. Return the native run dict."""
        path = _new(out) if out is not None else None
        if sum(item is not None for item in (agent, policy, client, command)) > 1:
            raise ValueError("choose only one agent, policy, client or command")
        if isinstance(agent, str):
            policy, agent = agent, None
        if timeout is not None and client is None and command is None:
            raise ValueError("timeout applies only to an external process")
        args = _options(self.name, options)
        if client is not None:
            command = python_client(client)
        if command is not None:
            with Process(command, DEFAULT_TIMEOUT if timeout is None else timeout) as choose:
                result = self._engine.run(actor=choose, **args)
        elif agent is not None:
            if not callable(agent):
                raise ValueError("agent must be a callable or a policy name")
            result = self._engine.run(actor=callback(agent), **args)
        else:
            policy = STUDIES[self.name][2] if policy is None else policy
            if policy not in self.policies:
                raise ValueError(f"choose a {self.name} policy from {', '.join(self.policies)}")
            result = self._engine.run(policy=policy, **args)
        if path is not None:
            save(path, result)
        return result

    def inspect(self, report):
        """Recompute outcomes from a dict or JSON path without calling the agent."""
        doc = read(report)
        if doc.get("schema") != STUDIES[self.name][1]:
            raise ValueError(f"expected a {self.name} run")
        return self._engine.inspect(doc)

    def report(self, report, output=None, *, lang="en"):
        """Verify and render a standalone HTML page, optionally saving it to a new file."""
        from .page import render

        if output is not None:
            _new(output)
        text = render(self.name, self.inspect(report), lang)
        if output is not None:
            write(output, text)
        return text
