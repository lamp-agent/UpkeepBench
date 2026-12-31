"""Build and recheck a small, versioned receipt without storing machine identifiers."""

from __future__ import annotations

import json
import re
import sys
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from .. import __version__, autonomy, environment, joint, skills
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..native.nanobot import study as nanobot
from ..release import current_protocol
from .criteria import EXPECTED, SCHEMA, STUDIES
from .evidence import COLLECT

MAX_BYTES = 64 * 1024
ROOT = Path(__file__).resolve().parent.parent
OS_NAMES = {"win32": "windows", "linux": "linux", "darwin": "macos"}
# In addition to the protocol ID, expose the drivers for this subset separately.
SOURCE_FILES = (
    "sdk/__init__.py",
    "sdk/core.py",
    "sdk/transport.py",
    "sdk/starter.py",
    "lab/catalog.py",
    "lab/guest.py",
    "native/nanobot/study.py",
    "compare/__init__.py",
    "compare/adapters.py",
    "compare/core.py",
    "compare/checkpoints.py",
    "compare/autonomy.py",
    "compare/skills.py",
    "compare/environment.py",
    "compare/joint.py",
    "reproduction/__init__.py",
    "reproduction/__main__.py",
    "reproduction/criteria.py",
    "reproduction/evidence.py",
    "reproduction/receipt.py",
)


class ReproductionError(ValueError):
    """A public stage or check failed. Messages omit the input and local system details."""


def _hash_source(name):
    text = (ROOT / name).read_text(encoding="utf8")
    return sha256(text.encode("utf8")).hexdigest()


def _experiment():
    identity = {
        "protocol_id": current_protocol(),
        "protocols": {
            "autonomy": autonomy.protocol_digest(),
            "skills": skills.protocol_digest(),
            "environment": environment.protocol_digest(),
            "joint": joint.protocol_digest(),
            "nanobot": nanobot.checked(),
        },
        "sources": hash_value({name: _hash_source(name) for name in SOURCE_FILES}),
        "materials": {
            "starter": _hash_source("sdk/starter.py"),
            "mail": _hash_source("services/office.py"),
            "skills": _hash_source("skills/workspace.py"),
            "environment": _hash_source("environment/evidence.py"),
            "joint": _hash_source("joint/worlds.py"),
            "nanobot": hash_value(parse((ROOT / "native/nanobot/calibration.json").read_bytes())),
        },
        "expectations": hash_value({"studies": STUDIES, "expected": EXPECTED}),
    }
    return {**identity, "digest": hash_value(identity)}


def plan():
    """Describe the fixed workload, comparison criteria and source identity without running it."""
    return {
        "schema": SCHEMA,
        "experiment": _experiment(),
        "studies": deepcopy(STUDIES),
        "expected": deepcopy(EXPECTED),
    }


def _runtime():
    return {
        "python": ".".join(map(str, sys.version_info[:3])),
        "os": OS_NAMES.get(sys.platform, "other"),
    }


def _witness(value):
    if value is None:
        return None
    if not (
        isinstance(value, str)
        and re.fullmatch("[0-9a-f]{8,16}", value)
        and re.search("[a-f]", value)
        and re.search("[0-9]", value)
    ):
        raise ReproductionError(
            "use a random lower-case hex code with 8 to 16 characters, letters and digits"
        )
    # Only a pseudonymous tag enters the file, never the supplied value.
    return hash_value([SCHEMA, "witness", value])[:16]


def _check_results(results):
    if not isinstance(results, dict) or results.keys() != EXPECTED.keys():
        raise ReproductionError("incomplete check coverage")
    for name, expected in EXPECTED.items():
        wanted = {"level": STUDIES[name]["level"], **expected}
        if canonical(results[name]) != canonical(wanted):
            raise ReproductionError(f"{name} results differ from the fixed criteria")


def _execute(experiment):
    results = {}
    for name, spec in STUDIES.items():
        try:
            measured = COLLECT[name]()
            matches = canonical(measured) == canonical(EXPECTED[name])
        except Exception:  # noqa: BLE001 - worker details may contain local paths or inputs.
            raise ReproductionError(f"{name} execution failed") from None
        if not matches:
            raise ReproductionError(f"{name} results differ from the fixed criteria")
        results[name] = {"level": spec["level"], **measured}
    if _experiment() != experiment:
        raise ReproductionError("experimental files changed during the run")
    return results


def run(*, witness=None):
    """Execute the public workload in fresh workspaces. No receipt is loaded or written."""
    tag = _witness(witness)
    experiment = _experiment()
    body = {
        "schema": SCHEMA,
        "experiment": experiment,
        "package_version": __version__,
        "runtime": _runtime(),
        "witness": tag,
        "results": _execute(experiment),
    }
    return {**body, "receipt_digest": hash_value(body)}


def _matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _validate(doc):
    fields = {
        "schema",
        "experiment",
        "package_version",
        "runtime",
        "witness",
        "results",
        "receipt_digest",
    }
    if type(doc) is not dict or set(doc) != fields or doc["schema"] != SCHEMA:
        raise ReproductionError("unexpected receipt format")
    runtime = doc["runtime"]
    if (
        not isinstance(runtime, dict)
        or set(runtime) != {"python", "os"}
        or runtime["os"] not in (*OS_NAMES.values(), "other")
        or not _matches(runtime["python"], r"3\.[1-9][0-9]\.[0-9]{1,3}")
        or not _matches(
            doc["package_version"], r"[0-9]{1,3}(\.[0-9]{1,3}){2}((a|b|rc|\.dev|\.post)[0-9]{1,3})?"
        )
        or (doc["witness"] is not None and not _matches(doc["witness"], "[a-f0-9]{16}"))
    ):
        raise ReproductionError("invalid public receipt metadata")
    if doc["receipt_digest"] != hash_value({k: v for k, v in doc.items() if k != "receipt_digest"}):
        raise ReproductionError("receipt digest mismatch")
    if canonical(doc["experiment"]) != canonical(_experiment()):
        raise ReproductionError("different experiment, sources or materials")
    _check_results(doc["results"])


def verify(receipt):
    """Check the supplied receipt and rerun all five checks. Return the original evidence."""
    _validate(receipt)
    actual = _execute(receipt["experiment"])
    if canonical(actual) != canonical(receipt["results"]):
        raise ReproductionError("fresh results differ from the receipt")
    return deepcopy(receipt)


def read(path):
    """Decode a bounded JSON document, rejecting duplicate keys. Use verify() to rerun it."""
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ReproductionError("oversize receipt")
    try:
        return parse(raw)
    except (ValueError, RecursionError, OverflowError):
        raise ReproductionError("invalid receipt JSON") from None


def write(path, receipt):
    """Write validated public fields to a new file, preserving any existing evidence."""
    _validate(receipt)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(receipt, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    return target
