"""Keep related submissions together and quarantine uncertain or conflicting candidates."""

from __future__ import annotations

from collections import Counter, defaultdict

from .manifest import checked

SPLITS = ("development", "candidate", "blocked")


def _components(cases, links):
    # A shared value joins a case to the first case carrying that value. Team and
    # owner aliases share a namespace, even when a party changes roles.
    first = {}
    edges = defaultdict(set)
    for name, case in cases.items():
        for field in (
            "project",
            "workflow",
            "change",
            "owner",
            "author_team",
            "source",
            "material_sha256",
        ):
            namespace = "party" if field in ("author_team", "owner") else field
            peer = first.setdefault((namespace, case[field]), name)
            if peer != name:
                edges[name].add(peer)
                edges[peer].add(name)
    for a, b in links:
        edges[a].add(b)
        edges[b].add(a)

    unseen = set(cases)
    for name in sorted(cases):
        if name not in unseen:
            continue
        pending = [name]
        unseen.remove(name)
        members = []
        while pending:
            current = pending.pop()
            members.append(current)
            newly_seen = edges[current] & unseen
            unseen.difference_update(newly_seen)
            pending.extend(newly_seen)
        yield sorted(members)


def _blocks(rows, custody, contributors, has_development):
    if not has_development:
        yield "missing_development_inventory"
    if any(r["intent"] == "development" for r in rows):
        yield "linked_to_development"
    unavailable = set(contributors)
    if custody is None:
        yield "missing_custody"
    else:
        officers = {custody["custodian"], custody["executor"]}
        entrants = set(custody["entrants"])
        if len(officers) < 2 or officers & (entrants | contributors):
            yield "custody_conflict"
        if any(r["owner"] in entrants or r["author_team"] in entrants for r in rows):
            yield "entrant_contributed"
        unavailable.update(officers | entrants)

    for row in rows:
        if row["public"] or row["debugged"]:
            yield "already_exposed"
        if row["public"] is None or row["debugged"] is None:
            yield "unknown_exposure"
        teams = {review["team"] for review in row["reviews"]}
        if len(teams) < 2:
            yield "missing_second_review"
        if teams & unavailable:
            yield "review_conflict"


def allocate(manifest):
    """Assign connected components of an already normalized manifest in stable order."""
    cases = {row["id"]: row for row in manifest["cases"]}
    has_development = any(r["intent"] == "development" for r in cases.values())
    contributors = {row[key] for row in cases.values() for key in ("author_team", "owner")}
    groups = []
    for members in _components(cases, manifest["links"]):
        rows = [cases[k] for k in members]
        reasons = []
        split = "development"
        if any(r["intent"] == "candidate" for r in rows):
            reasons = sorted(set(_blocks(rows, manifest["custody"], contributors, has_development)))
            split = "blocked" if reasons else "candidate"
        groups.append({"members": members, "split": split, "reasons": reasons})
    return groups


def counts(groups):
    return {
        split: {
            "groups": sum(g["split"] == split for g in groups),
            "cases": sum(len(g["members"]) for g in groups if g["split"] == split),
        }
        for split in SPLITS
    }


def inspect(path, materials):
    manifest = checked(path, materials)
    groups = allocate(manifest)
    return manifest, groups


def summary(manifest, groups):
    """Report counts and policy checks without emitting any contributor labels."""
    rows = manifest["cases"]
    return {
        "scope": "local_declarations",
        "splits": counts(groups),
        "origins": dict(Counter(r["origin"] for r in rows)),
        "permissions": dict(Counter(r["permission"]["scope"] for r in rows)),
        "redactions": dict(Counter(r["redaction"]["status"] for r in rows)),
        "public_cases": sum(r["public"] is True for r in rows),
        "debugged_cases": sum(r["debugged"] is True for r in rows),
        "unknown_exposure_cases": sum(r["public"] is None or r["debugged"] is None for r in rows),
        "review_records": sum(len(r["reviews"]) for r in rows),
        "cases_with_two_review_teams": sum(
            len({review["team"] for review in r["reviews"]}) >= 2 for r in rows
        ),
        "blocked_groups_by_reason": dict(Counter(reason for g in groups for reason in g["reasons"])),
    }


def eligible(groups, require_candidates=False):
    if any(g["split"] == "blocked" for g in groups):
        return False
    return not require_candidates or any(g["split"] == "candidate" for g in groups)
