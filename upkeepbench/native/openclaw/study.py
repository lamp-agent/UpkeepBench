"""Verify one-to-one request pairing across the Nanobot and OpenClaw filing runs."""

from __future__ import annotations

from hashlib import sha256

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from ..nanobot import panel, providers
from ..nanobot import study as original
from . import CALIBRATION, PROTOCOL, runtime

FILES = ("loader.mjs", "worker.mjs", "runtime.py", "study.py")


def design():
    return {
        "sources": runtime.LOCK,
        "panel": original.checked(),
        "controls": original.CALIBRATION,
        "files": {
            name: sha256((runtime.ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in FILES
        },
    }


def checked():
    if hash_value(design()) != PROTOCOL:
        raise ValueError("OpenClaw replay protocol changed")
    if hash_value(parse((runtime.ROOT / "sources.json").read_bytes())) != runtime.LOCK:
        raise ValueError("OpenClaw source manifest changed")
    return PROTOCOL


def resolve(source):
    if isinstance(source, str) and source in providers.CONTROLS:
        return original.review()[source]
    if isinstance(source, dict):
        original.inspect(source)
        return source
    raise ValueError("expected a control name or a complete Nanobot run")


def _project(doc, worker=None):
    seen = {}

    def offline(turn):
        while turn.respond() is not None:
            pass
        seen[turn.tag] = runtime.evidence(turn)

    result = panel.panel(doc["provider"], tape=doc["turns"], execute=worker or offline)
    if canonical(result) != canonical({key: doc[key] for key in result}):
        raise ValueError("OpenClaw filing results diverged")
    observations = seen if worker is None else worker.observed
    if set(observations) != set(result["turns"]):
        raise ValueError("incomplete OpenClaw run")
    # Original inference usage remains in the source log. This run has no inference.
    counts = dict(result["counts"])
    for key in ("prompt_tokens", "completion_tokens", "elapsed_ms"):
        del counts[key]
    return {"observations": observations, "paths": result["paths"], "counts": counts}


def _report(source, doc, versions, results):
    runtime.validate_runtime(versions)
    return {
        "protocol": checked(),
        "source": source,
        "source_digest": hash_value(doc),
        "runtime": versions,
        **results,
    }


def collect(source, *, root=runtime.DEFAULT):
    checked()
    doc = resolve(source)
    with runtime.Native(root) as worker:
        results = _project(doc, worker)
        report = _report(source, doc, worker.runtime, results)
    inspect(report)
    return report


def inspect(report, *, fresh=False, root=runtime.DEFAULT):
    if not isinstance(report, dict) or report.get("protocol") != checked():
        raise ValueError("different OpenClaw filing experiment")
    try:
        source = report["source"]
        doc = resolve(source)
        results = _project(doc)
        expected = _report(source, doc, report["runtime"], results)
        if canonical(report) != canonical(expected):
            raise ValueError("different source, requests, tools, sessions or scores")
    except (KeyError, TypeError, IndexError, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError("malformed OpenClaw report") from exc
    if fresh:
        with runtime.Native(root) as worker:
            if canonical(_project(doc, worker)) != canonical(results):
                raise ValueError("fresh OpenClaw operations differ from the report")
    return results["counts"]


def review(*, fresh=False, root=runtime.DEFAULT):
    reports = parse((runtime.ROOT / "calibration.json").read_bytes())
    if hash_value(reports) != CALIBRATION or set(reports) != set(providers.CONTROLS):
        raise ValueError("different OpenClaw calibration")
    for name in providers.CONTROLS:
        if reports[name]["source"] != name:
            raise ValueError("wrong OpenClaw control")
        inspect(reports[name], fresh=fresh, root=root)
    return reports
