"""Replay fixed decisions. Verify the application and SDK session evidence separately."""

from __future__ import annotations

from hashlib import sha256

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from ..nanobot import panel, providers
from ..nanobot import study as original
from . import CALIBRATION, PROTOCOL, validation
from .runtime import Native

FILES = ("worker.py", "validation.py", "runtime.py", "study.py", "requirements.txt")


def design():
    return {
        "sdk": validation.SDK,
        "filing": original.checked(),
        "controls": original.CALIBRATION,
        "files": {
            name: sha256((validation.ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in FILES
        },
    }


def checked():
    if hash_value(design()) != PROTOCOL:
        raise ValueError("the SDK replay protocol changed")
    return PROTOCOL


def _resolve(source):
    if type(source) is str and source in providers.CONTROLS:
        return original.review()[source]
    if type(source) is dict:
        original.inspect(source)
        return source
    raise ValueError("expected a control name or a Nanobot report")


def _projection(doc, worker):
    """Reuse the panel's scoring. A live worker must agree with each provider input and tool result."""
    offline = {}

    def reconstruct(turn):
        while turn.respond() is not None:
            pass
        offline[turn.tag] = validation.record(turn)

    result = panel.panel(
        doc["provider"],
        execute=worker if worker is not None else reconstruct,
        tape=doc["turns"],
    )
    if canonical({key: doc[key] for key in result}) != canonical(result):
        raise ValueError("filing outcomes differ across runners")
    receipts = offline if worker is None else worker.receipts
    if set(receipts) != set(result["turns"]):
        raise ValueError("missing SDK observations")
    # Inference usage belongs to the original provider. No inference is billed in this replay.
    metrics = {
        k: v
        for k, v in result["counts"].items()
        if k not in {"elapsed_ms", "prompt_tokens", "completion_tokens"}
    }
    return {"observations": receipts, "paths": result["paths"], "counts": metrics}


def _report(source, doc, runtime, projection):
    validation.runtime(runtime)
    return {
        "protocol": checked(),
        "source": source,
        "source_digest": hash_value(doc),
        "runtime": runtime,
        **projection,
    }


def collect(source, *, python):
    """Execute ten new service processes from a verified control or saved Nanobot transcript."""
    checked()
    doc = _resolve(source)
    with Native(python) as worker:
        projection = _projection(doc, worker)
        result = _report(source, doc, worker.runtime, projection)
    inspect(result)
    return result


def inspect(report, *, python=None):
    if type(report) is not dict or report.get("protocol") != checked():
        raise ValueError("different SDK filing protocol")
    try:
        source = report["source"]
        doc = _resolve(source)
        expected = _projection(doc, None)
        rebuilt = _report(source, doc, report["runtime"], expected)
        if canonical(rebuilt) != canonical(report):
            raise ValueError("SDK files, session evidence or results differ from the replay")
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        raise ValueError("malformed SDK replay") from exc
    if python is not None:
        with Native(python) as worker:
            if canonical(_projection(doc, worker)) != canonical(expected):
                raise ValueError("fresh SDK observations differ from the archive")
    return expected["counts"]


def review(*, python=None):
    reports = parse((validation.ROOT / "calibration.json").read_bytes())
    if hash_value(reports) != CALIBRATION or set(reports) != set(providers.CONTROLS):
        raise ValueError("different SDK calibration")
    for name in providers.CONTROLS:
        if reports[name]["source"] != name:
            raise ValueError("wrong control replay")
        inspect(reports[name], python=python)
    return reports
