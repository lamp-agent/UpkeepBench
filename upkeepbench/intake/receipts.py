"""Commit to a checked local inventory. The public receipt contains no case-level records."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from pathlib import Path

from .manifest import canonical, read
from .plan import counts, eligible, inspect

RECEIPT = "upkeepbench.intake.commitment/1"


class Conflict(ValueError):
    """An inventory may be well formed yet unsuitable for the requested comparison."""


def _receipt(manifest, groups, nonce):
    data = {"schema": RECEIPT, "manifest": manifest, "groups": groups, "nonce": nonce}
    return {
        "schema": RECEIPT,
        "splits": counts(groups),
        "sha256": hashlib.sha256(canonical(data)).hexdigest(),
    }


def _inventory(path, materials, require_candidates):
    manifest, groups = inspect(path, materials)
    if not eligible(groups, require_candidates):
        raise Conflict("blocked groups or missing candidates, run check to inspect the counts")
    return manifest, groups


def _destinations(materials, *outputs):
    base = Path(materials).resolve()
    destinations = set()
    for output in outputs:
        file = Path(output).resolve()
        if base in file.parents or file == base or file.exists() or file in destinations:
            raise ValueError("choose distinct, new output files outside the material directory")
        destinations.add(file)


def _write(path, data, mode):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(
        path, "x", encoding="utf8", newline="\n", opener=lambda name, flags: os.open(name, flags, mode)
    ) as stream:
        json.dump(data, stream, sort_keys=True, indent=2)
        stream.write("\n")


def save_plan(path, materials, groups):
    _destinations(materials, path)
    _write(path, {"scope": "local_only", "groups": groups}, 0o600)


def commit(path, materials, *, out, opening, require_candidates=False):
    """Write a separate local opening, then the aggregate public receipt."""
    manifest, groups = _inventory(path, materials, require_candidates)
    _destinations(materials, out, opening)
    nonce = secrets.token_hex(32)
    receipt = _receipt(manifest, groups, nonce)
    _write(opening, {"nonce": nonce}, 0o600)
    _write(out, receipt, 0o644)
    return receipt


def verify(path, materials, *, receipt, opening, require_candidates=False):
    """Re-check the inventory and compare against an independently retained public receipt."""
    manifest, groups = _inventory(path, materials, require_candidates)
    local = read(opening)
    if type(local) is not dict or set(local) != {"nonce"}:
        raise ValueError("invalid local opening")
    nonce = local["nonce"]
    if type(nonce) is not str or not re.fullmatch("[a-f0-9]{64}", nonce):
        raise ValueError("invalid local opening")
    expected = _receipt(manifest, groups, nonce)
    if canonical(read(receipt)) != canonical(expected):
        raise Conflict("the verified inventory and the retained receipt differ")
    return expected
