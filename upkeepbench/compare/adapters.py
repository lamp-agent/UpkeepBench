"""Explicitly select a verifier from the local report schema."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path

from ..lab.guest import parse
from . import checkpoints
from .core import Run, pair_runs


def _lazy(name, operation="as_run"):
    """Resolve only a module named in this table when its schema is requested."""

    def read(doc):
        try:
            adapter = import_module("." + name, __package__)
        except ImportError as error:
            raise ValueError(
                f"{name} comparison is unavailable in this checkout"
            ) from error
        return getattr(adapter, operation)(doc)

    return read


# Each adapter returns one verified Run. Its optional finalizer adds task-level
# context to a complete comparison, after all pairing checks have passed.
_MEMORY = (_lazy("memory"), None)
_NANOBOT = (_lazy("nanobot"), _lazy("nanobot", "summarize"))
ADAPTERS = {
    "upkeepbench.autonomy.pilot/1": (
        _lazy("pilot", "service"),
        _lazy("autonomy", "summarize"),
    ),
    "upkeepbench.joint.pilot/1": (
        _lazy("pilot", "weekly"),
        _lazy("joint", "summarize"),
    ),
    "upkeepbench.followup/1": (_lazy("followup"), _lazy("followup", "summarize")),
    "upkeepbench.autonomy/1": (_lazy("autonomy"), _lazy("autonomy", "summarize")),
    "upkeepbench.skills/0.18": (_lazy("skills"), checkpoints.summarize),
    "upkeepbench.environment/1": (_lazy("environment"), checkpoints.summarize),
    "upkeepbench.joint/1": (_lazy("joint"), _lazy("joint", "summarize")),
}


def _adapter(doc):
    if not isinstance(doc, dict):
        raise ValueError("expected a local run object")  # noqa: TRY004 - invalid JSON document
    if "schema" not in doc and "design" in doc and "records" in doc:
        schema = (
            doc["design"].get("schema") if isinstance(doc["design"], dict) else None
        )
        if schema not in ("upkeepbench.autonomy.pilot/1", "upkeepbench.joint.pilot/1"):
            raise ValueError("unsupported pilot declaration")
        return ADAPTERS[schema]
    if "schema" not in doc:
        # Both the memory and Nanobot files predate schema tags. Reject a
        # truncated integration report instead of trying another verifier.
        if "provider" in doc or "turns" in doc:
            if set(doc) != {
                "protocol",
                "provider",
                "runtime",
                "turns",
                "openings",
                "paths",
                "counts",
            }:
                raise ValueError("expected a complete Nanobot run")
            return _NANOBOT
        return _MEMORY
    schema = doc["schema"]
    if not isinstance(schema, str) or schema not in ADAPTERS:
        raise ValueError("unsupported run schema")
    return ADAPTERS[schema]


def as_run(doc: dict) -> Run:
    """Rebuild the decisions of one local run through its own verifier."""
    reader, _ = _adapter(doc)
    return reader(doc)


def _compare(base, candidate):
    schema, adapter, left = base
    if _adapter(candidate) != adapter or candidate.get("schema") != schema:
        raise ValueError("different run schemas")
    reader, finalize = adapter
    report = pair_runs(left, reader(candidate))
    if finalize is not None:
        finalize(report)
    return report


def _first(doc):
    adapter = _adapter(doc)
    return doc.get("schema"), adapter, adapter[0](doc)


def compare_runs(base: dict, candidate: dict) -> dict:
    """Recompute both local reports before comparing any outcome."""
    return _compare(_first(base), candidate)


def compare_files(base: Path, candidate: Path) -> dict:
    """Reduce the first report to verified cases before loading the second."""
    left = _first(parse(base.read_bytes()))
    return _compare(left, parse(candidate.read_bytes()))
