"""Read declarative incidents. Only the offline worker executes a probe or upstream module."""

from __future__ import annotations

import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse

HERE = Path(__file__).resolve().parent
ROOT = Path("studies/incidents-v0.12")
CACHE = Path("runs/incidents/sources")
SIDES = ("before", "after")
TYPES = ("incident", "control")
SLUG = r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"
FIELDS = {"id", "repo", "before", "after", "source", "title", "fault", "scope", "files", "cases"}


@dataclass(frozen=True)
class Incident:
    spec: dict
    probe: str
    language: str

    @property
    def name(self):
        return self.spec["id"]

    @property
    def cases(self):
        return self.spec["cases"]

    @property
    def identity(self):
        return {
            "spec": hash_value(self.spec),
            "probe": sha256(self.probe.encode()).hexdigest(),
            "language": self.language,
        }


def _name(value, pattern=SLUG):
    return isinstance(value, str) and bool(re.fullmatch(pattern, value))


def valid_path(name):
    return (
        _name(name, r"[a-zA-Z0-9_@.-]+(?:/[a-zA-Z0-9_@.-]+)*")
        and all(part not in {".", ".."} for part in name.split("/"))
        and name.endswith((".py", ".ts", ".js", ".mjs", ".json", ".cjs"))
    )


def validate_observation(obj):
    if not isinstance(obj, dict) or not obj:
        raise ValueError("expected nonempty observation object")
    for field, value in obj.items():
        if not _name(field, r"[a-z][a-z0-9_]*"):
            raise ValueError("invalid observation key")
        values = value if isinstance(value, list) else [value]
        if any(type(item) not in (bool, int, str) for item in values):
            raise ValueError("observations must use plain strings, booleans and integers")
    if len(canonical(obj)) > 16384:
        raise ValueError("oversize observation")


def validate(spec):
    if not isinstance(spec, dict) or set(spec) != FIELDS or not _name(spec["id"]):
        raise ValueError("unknown incident schema")
    if any(not isinstance(spec[k], str) or not spec[k].strip() for k in FIELDS - {"files", "cases"}):
        raise ValueError("missing incident metadata")
    if not _name(spec["repo"], r"[\w-]+/[\w.-]+") or spec["repo"].split("/")[1] in {".", ".."}:
        raise ValueError("bad repository")
    if not all(_name(spec[k], r"[a-f0-9]{40}") for k in SIDES) or spec["before"] == spec["after"]:
        raise ValueError("need two distinct immutable upstream revisions")
    prefix = "https://github.com/" + spec["repo"] + "/"
    if not spec["source"].startswith(prefix) or not re.fullmatch(
        r"(?:commit/" + spec["after"] + r"|pull/[1-9][0-9]*)", spec["source"][len(prefix) :]
    ):
        raise ValueError("invalid source link")
    paths = spec["files"]
    if (
        not isinstance(paths, list)
        or not paths
        or not all(map(valid_path, paths))
        or len({p.casefold() for p in paths}) != len(paths)
    ):
        raise ValueError("invalid or ambiguous upstream file list")
    if not isinstance(spec["cases"], list):
        raise ValueError("expected case list")
    names, inputs, kinds = set(), set(), set()
    for case in spec["cases"]:
        if (
            not isinstance(case, dict)
            or set(case) - {"symptom"} != {"id", "kind", "input", "expected"}
            or not _name(case["id"])
            or case["kind"] not in TYPES
            or not isinstance(case["input"], dict)
        ):
            raise ValueError("malformed condition")
        validate_observation(case["expected"])
        if case["kind"] == "incident":
            symptom = case.get("symptom")
            validate_observation(symptom)
            if any(
                key not in case["expected"] or canonical(val) == canonical(case["expected"][key])
                for key, val in symptom.items()
            ):
                raise ValueError("symptoms must describe specific deviations from healthy behavior")
        elif "symptom" in case:
            raise ValueError("healthy control has a declared failure")
        names.add(case["id"])
        inputs.add(canonical(case["input"]))
        kinds.add(case["kind"])
    if len(names) != len(spec["cases"]) or len(inputs) != len(names) or set(TYPES) != kinds:
        raise ValueError("each incident needs unique conditions, inputs and a healthy control")


def read_incident(name):
    if not _name(name):
        raise ValueError("invalid incident id")
    spec = parse((HERE / "cases" / (name + ".json")).read_bytes())
    validate(spec)
    files = [p for p in (HERE / "probes").glob(name + ".*") if p.suffix in (".py", ".mjs")]
    if spec["id"] != name or len(files) != 1:
        raise ValueError("expected matching case and probe")
    path = files[0]
    return Incident(spec, path.read_text(encoding="utf8"), "python" if path.suffix == ".py" else "node")


def suite():
    names = {p.stem for p in (HERE / "cases").glob("*.json")}
    probes = {p.stem for p in (HERE / "probes").iterdir() if p.suffix in (".py", ".mjs")}
    if not names or names != probes:
        raise ValueError("missing or unused probes")
    items = {name: read_incident(name) for name in sorted(names)}
    if len({(c.spec["repo"], c.spec["after"]) for c in items.values()}) != len(items):
        raise ValueError("one incident per upstream change")
    return items
