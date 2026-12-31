"""Twelve public, deterministic business services and separately specified example receipts."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from . import office, operations

SERVICES = tuple(sorted((*office.CATALOG, *operations.CATALOG)))


def definition(slug):
    if slug not in SERVICES:
        raise ValueError("unknown service")
    return deepcopy((office.CATALOG | operations.CATALOG)[slug])


def execute(slug, job, setting):
    implementation = office if slug in office.CATALOG else operations
    return implementation.execute(slug, deepcopy(job), setting)


def audit():
    if len(set(SERVICES)) != 12 or len(SERVICES) != 12:
        raise ValueError("missing or duplicate service")
    domains, people = {}, set()
    checked = 0
    for slug in SERVICES:
        entry = definition(slug)
        domain = entry["domain"]
        domains[domain] = domains.get(domain, 0) + 1
        people.add(entry["owner"])
        options = entry["options"]
        if len(set(options)) != 3 or len(options) != 3 or len(entry["jobs"]) != 3:
            raise ValueError(f"different task coverage for {slug}")
        for job, expected in zip(entry["jobs"], entry["expected"], strict=True):
            if set(expected) != set(options) or len(set(map(canonical, expected.values()))) != 3:
                raise ValueError(f"indistinguishable settings in {slug}")
            for option in options:
                if canonical(execute(slug, job, option)) != canonical(expected[option]):
                    raise ValueError(f"business output mismatch in {slug}")
                checked += 1
    if len(people) != 12 or len(domains) != 6 or set(domains.values()) != {2}:
        raise ValueError("incomplete owner or domain coverage")
    return {"workflows": len(SERVICES), "domains": domains, "receipts": checked}


def fingerprint():
    return hash_value(
        {
            name: sha256(Path(__file__).with_name(name).read_text(encoding="utf8").encode()).hexdigest()
            for name in ("__init__.py", "office.py", "operations.py")
        }
    )
