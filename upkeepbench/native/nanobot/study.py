"""Lock the integration design, verify saved decisions, and optionally repeat native file operations."""

from __future__ import annotations

from hashlib import sha256

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from . import assets, panel, providers
from .runtime import Native

FILES = (
    "assets.py",
    "contract.py",
    "panel.py",
    "providers.py",
    "runtime.py",
    "worker.py",
    "requirements.txt",
)
PROTOCOL = "40a41347acff172f64b4eef3db6c66d2914a20e6d0346f77f3b6dc4741b26bd0"
CALIBRATION = "c20d005f8e54a388bfa1d73f7f9d4f23beb8f63e22da47fab411a1988654f783"


def design():
    return {
        "source": assets.COMMIT,
        "source_digest": assets.SOURCE,
        "tokenizer": assets.TOKENIZER,
        "files": {
            filename: sha256((assets.ROOT / filename).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for filename in FILES
        },
    }


def checked():
    if hash_value(design()) != PROTOCOL:
        raise ValueError("different Nanobot experiment design")
    return PROTOCOL


def collect(
    *, checkout, python, provider="scripted", tokenizer=assets.DEFAULT_TOKENIZER, weights=None, port=None
):
    checked()
    if provider == "local":
        if weights is None or port is None:
            raise ValueError("local requires --weights and --port")
        actor = providers.Local(weights, port)
        who = actor.who
    else:
        if weights is not None or port is not None:
            raise ValueError("model arguments require --provider local")
        actor, who = None, {"name": provider}
    providers.check_identity(who)
    with Native(checkout, python, tokenizer) as engine:
        result = panel.panel(who, execute=engine, actor=actor)
        if actor is not None and actor.identity() != who:
            raise ValueError("model changed during collection")
        doc = {
            "protocol": checked(),
            "provider": who,
            "runtime": engine.runtime,
            **result,
        }
    inspect(doc)
    return doc


def inspect(doc, *, checkout=None, python=None, tokenizer=assets.DEFAULT_TOKENIZER):
    if not isinstance(doc, dict) or doc.get("protocol") != checked():
        raise ValueError("different Nanobot experiment")
    if (checkout is None) != (python is None):
        raise ValueError("native replay requires both --checkout and --python")
    try:
        assets.validate_runtime(doc["runtime"])
        who, tape = doc["provider"], doc["turns"]
        if not isinstance(tape, dict):
            raise ValueError("missing recorded turns")
        result = panel.panel(who, tape=tape)
        if who["name"] == "local":
            for turn in tape.values():
                for call in turn["calls"]:
                    usage = call["record"]["usage"]
                    if not 1 <= usage["prompt_tokens"] <= 8192:
                        raise ValueError("missing or excessive local prompt usage")
                    if call["record"]["content"] and usage["completion_tokens"] == 0:
                        raise ValueError("missing local completion usage")
        expected = {"protocol": PROTOCOL, "provider": who, "runtime": doc["runtime"], **result}
        if canonical(expected) != canonical(doc):
            raise ValueError("published scores differ from the recorded calls")
    except (IndexError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise ValueError("malformed Nanobot integration record") from error
    if checkout is not None:
        with Native(checkout, python, tokenizer) as engine:
            fresh = panel.panel(who, execute=engine, tape=tape)
        if canonical(result) != canonical(fresh):
            raise ValueError("native observations changed")
    return result["counts"]


def review(**kwargs):
    docs = parse((assets.ROOT / "calibration.json").read_bytes())
    if hash_value(docs) != CALIBRATION or set(docs) != set(providers.CONTROLS):
        raise ValueError("different calibration data")
    for name in providers.CONTROLS:
        if docs[name]["provider"] != {"name": name}:
            raise ValueError("wrong calibration policy")
        inspect(docs[name], **kwargs)
    return docs
