"""Collect and independently reconstruct controlled and recorded native Hermes runs."""

from __future__ import annotations

from hashlib import sha256

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from ..nanobot import panel, providers
from ..nanobot import study as nanobot
from . import assets, evidence
from .runtime import Native

FILES = ("assets.py", "evidence.py", "runtime.py", "worker.py", "requirements.txt", "sources.txt")
PROTOCOL = "ccca869872eb6a8369ee10d820effd611e418e16042823e09793d5da5f573407"
CALIBRATION = "479312c2bea5cc17e9c8cf1109f6aea479eb6cfd65f3e49a1276a2accca7bb96"


def design():
    return {
        "source": assets.COMMIT,
        "source_digest": assets.SOURCE,
        "filing_panel": nanobot.checked(),
        "files": {
            name: sha256((assets.ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in FILES
        },
    }


def checked():
    if hash_value(design()) != PROTOCOL:
        raise ValueError("different Hermes experiment design")
    return PROTOCOL


def _source(doc):
    nanobot.inspect(doc)
    if doc["provider"]["name"] != "local":
        raise ValueError("replay needs a Nanobot local-model record")
    return {"protocol": doc["protocol"], "runtime": doc["runtime"], "sha256": hash_value(doc)}


def collect(*, python, archive=assets.ARCHIVE, provider=None, replay=None):
    checked()
    if replay is not None:
        if provider is not None:
            raise ValueError("choose either a controlled provider or replay")
        source = _source(replay)
        who, tape = replay["provider"], replay["turns"]
    else:
        if provider is not None and provider not in providers.CONTROLS:
            raise ValueError("unknown Hermes control")
        who, tape, source = {"name": provider or "scripted"}, None, None
    with Native(python, archive) as engine:
        result = panel.panel(who, execute=engine, tape=tape)
        doc = {
            "protocol": checked(),
            "provider": who,
            "runtime": engine.runtime,
            "observations": engine.observations,
            "replay": source,
            **result,
        }
    inspect(doc)
    return doc


def inspect(doc, *, python=None, archive=assets.ARCHIVE):
    if not isinstance(doc, dict) or doc.get("protocol") != checked():
        raise ValueError("different Hermes experiment")
    observations = {}

    def reconstruct(turn):
        while turn.respond() is not None:
            pass
        observations[turn.tag] = evidence.expected(turn)

    try:
        assets.validate_runtime(doc["runtime"])
        who, tape = doc["provider"], doc["turns"]
        if not isinstance(tape, dict):
            raise ValueError("missing recorded turns")
        result = panel.panel(who, tape=tape, execute=reconstruct)
        replay = None
        if who["name"] == "local":
            replay = _source(
                {
                    "protocol": doc["replay"]["protocol"],
                    "runtime": doc["replay"]["runtime"],
                    "provider": who,
                    **result,
                }
            )
        expected = {
            "protocol": PROTOCOL,
            "provider": who,
            "runtime": doc["runtime"],
            "observations": observations,
            "replay": replay,
            **result,
        }
        if canonical(doc) != canonical(expected):
            raise ValueError("different Hermes evidence, replay source or scores")
    except (IndexError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise ValueError("malformed Hermes integration record") from error
    if python is not None:
        with Native(python, archive) as engine:
            fresh = panel.panel(who, execute=engine, tape=tape)
        if canonical(fresh) != canonical(result) or canonical(engine.observations) != canonical(
            observations
        ):
            raise ValueError("native Hermes observations changed")
    return result["counts"]


def review(**kwargs):
    docs = parse((assets.ROOT / "calibration.json").read_bytes())
    if hash_value(docs) != CALIBRATION or set(docs) != set(providers.CONTROLS):
        raise ValueError("different Hermes calibration data")
    for name in providers.CONTROLS:
        if docs[name]["provider"] != {"name": name}:
            raise ValueError("wrong Hermes control")
        inspect(docs[name], **kwargs)
    return docs
