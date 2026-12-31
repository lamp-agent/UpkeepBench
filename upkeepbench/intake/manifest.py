"""Parse local declarations and match them to inert material files."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

SCHEMA = "upkeepbench.intake/1"
LABELS = ("id", "project", "workflow", "change", "owner", "author_team", "source", "revision")
REQUIRED = (*LABELS, "origin", "permission", "redaction", "material_sha256", "intent")
CUSTODY = ("custodian", "executor", "mandate", "development_inventory")
ROLES = ("reviewer", "team", "record")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf8")


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject(_):
    raise ValueError("non-finite number")


def read(path):
    try:
        return json.loads(
            Path(path).read_text(encoding="utf-8-sig"),
            object_pairs_hook=_unique,
            parse_constant=_reject,
        )
    except (UnicodeError, RecursionError, ValueError):
        raise ValueError("invalid JSON or duplicate keys") from None


def _fields(row, required, optional=()):
    if type(row) is not dict or not set(required) <= row.keys() <= set(required) | set(optional):
        raise ValueError("missing or unexpected fields")


def _label(value):
    if type(value) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,63}", value):
        raise ValueError("use opaque lowercase labels of 1 to 64 characters")
    return value


def _case(row, reviewers, records):
    _fields(row, REQUIRED, ("public", "debugged", "reviews"))
    for key in LABELS:
        _label(row[key])
    if row["intent"] not in ("development", "candidate"):
        raise ValueError("unknown split intent")
    if row["origin"] not in ("synthetic", "adapted", "contributed"):
        raise ValueError("unknown source category")
    digest = row["material_sha256"]
    if type(digest) is not str or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("expected a lowercase SHA-256 material digest")
    for flag in ("public", "debugged"):
        if row.get(flag) is not None and type(row[flag]) is not bool:
            raise ValueError("exposure fields must be Boolean or null")
    permission = row["permission"]
    _fields(permission, ("scope", "record"))
    _label(permission["record"])
    if permission["scope"] not in ("redistribute", "evaluation"):
        raise ValueError("no authorized use recorded")
    if row.get("public") and permission["scope"] != "redistribute":
        raise ValueError("public material needs redistribution permission")
    redaction = row["redaction"]
    _fields(redaction, ("status", "record"))
    _label(redaction["record"])
    if redaction["status"] != "reviewed" and not (
        row["origin"] == "synthetic" and redaction["status"] == "synthetic"
    ):
        raise ValueError("missing redaction review")

    reviews = row.get("reviews", [])
    if type(reviews) is not list:
        raise ValueError("expected a list of review records")
    seen = set()
    for review in reviews:
        _fields(review, (*ROLES, "decision", "material_sha256"))
        for key in ROLES:
            _label(review[key])
        if review["decision"] != "accept" or review["material_sha256"] != digest:
            raise ValueError("unresolved review or approval for different material")
        person, team = review["reviewer"], review["team"]
        if person in seen or review["record"] in records:
            raise ValueError("duplicate reviewer or reused review record")
        if reviewers.setdefault(person, team) != team:
            raise ValueError("inconsistent reviewer affiliation")
        seen.add(person)
        records.add(review["record"])
    return {
        **row,
        "reviews": sorted(reviews, key=lambda r: r["reviewer"]),
        "public": row.get("public"),
        "debugged": row.get("debugged"),
    }


def _custody(row):
    if row is None:
        return None
    _fields(row, (*CUSTODY, "entrants"))
    for key in CUSTODY:
        _label(row[key])
    teams = row["entrants"]
    if type(teams) is not list or not teams:
        raise ValueError("list the participating teams")
    for team in teams:
        _label(team)
    if len(set(teams)) != len(teams):
        raise ValueError("duplicate participating team")
    return {**row, "entrants": sorted(teams)}


def normalize(doc):
    """Return a deterministic inventory, independent of row, link and review order."""
    _fields(doc, ("schema", "cases"), ("links", "custody"))
    if doc["schema"] != SCHEMA or type(doc["cases"]) is not list or not doc["cases"]:
        raise ValueError("expected an intake manifest with at least one case")
    cases, reviewers, records = {}, {}, set()
    for index, row in enumerate(doc["cases"], 1):
        try:
            item = _case(row, reviewers, records)
        except ValueError as err:
            raise ValueError(f"case {index}: {err}") from None
        if item["id"] in cases:
            raise ValueError("duplicate case identifier")
        cases[item["id"]] = item
    links = set()
    if type(doc.get("links", [])) is not list:
        raise ValueError("expected a list of links")
    for edge in doc.get("links", []):
        if type(edge) is not list or len(edge) != 2:
            raise ValueError("each link needs two identifiers")
        a, b = sorted(_label(v) for v in edge)
        if a == b or a not in cases or b not in cases or (a, b) in links:
            raise ValueError("self, unknown or repeated case link")
        links.add((a, b))
    return {
        "schema": SCHEMA,
        "cases": [cases[k] for k in sorted(cases)],
        "links": [list(edge) for edge in sorted(links)],
        "custody": _custody(doc.get("custody")),
    }


def fingerprint(path):
    """Hash an opaque file without parsing or executing its contents."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular material file")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checked(path, materials):
    manifest = normalize(read(path))
    folder = Path(materials)
    expected = {r["id"] + ".json": r["material_sha256"] for r in manifest["cases"]}
    if folder.is_symlink() or not folder.is_dir() or {p.name for p in folder.iterdir()} != set(expected):
        raise ValueError("material directory must contain exactly one <id>.json per case")
    for name, digest in expected.items():
        if fingerprint(folder / name) != digest:
            raise ValueError("material differs from its recorded digest")
    return manifest
