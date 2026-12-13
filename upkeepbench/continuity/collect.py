"""Collect pre-shutdown writes first. Cold requests are shuffled and stateless."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from random import Random
from time import perf_counter

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..upgrade.collect import save
from ..watch.collect import request as complete, check_server, validate
from ..watch.study import read, validate_design
from . import protocol
from .protocol import panel, decode, request


def design(root=Path("studies")):
    models = validate_design(root / "watch-v0.5")
    return dict(
        models={k: models[k] for k in ("large", "granite")},
        panel=protocol.manifest(),
        protocol=sha256(Path(protocol.__file__).read_text(encoding="utf8").encode()).hexdigest(),
        population="Eight synthetic executable services. For each, 16 receipt twins cover all 32 error masks.",
        selection="Seed 601. Within each service include the pair containing zero errors and the pair "
                  "containing five, then draw two of the other fourteen pairs without replacement. "
                  "This overweights healthy and completely displaced installations.",
        primary="Strict success with own note minus strict success with no note, averaged over the 8 services. "
                "Require valid handoff when used, correct service for both users on both dates, no redundant "
                "edits. An invalid action is atomic and keeps the original queue. No retries.",
        secondary="Full history, both twins correct, unnecessary writes, immediate and delayed service, "
                  "note swaps, component diagnostics, cluster leave-one-out. Descriptive only. Erased twins "
                  "share one precommitted answer by design and cannot both pass.",
        budget=dict(context=8192, seed=42, temperature=0, max_tokens=192, note_characters=160),
        order="Each model writes all 64 notes first. Fresh conversations for all 160 cold calls. "
              "One shuffled pass per phase. Shared erased decisions count once toward cost.")


def collection(label, call):
    population = panel(sample=True)
    rng = Random("continuity/order/" + label)
    rng.shuffle(population)
    data, notes = [], {}

    def ask(e, arm, prompt):
        key = e.family, e.pair, e.side
        tag = "-".join(map(str, (*key, arm)))
        raw = call(tag, prompt)
        validate(raw, limit=192)
        data.append(dict(tag=tag, request=hash_value(prompt), record=raw))
        return raw

    for e in population:
        raw = ask(e, "write", request(e, "write"))
        notes[e.family, e.pair, e.side] = decode(raw, write=True)[0] or ""
    tasks = [(e, arm) for e in population for arm in protocol.ARMS if arm != "erased" or not e.side]
    rng.shuffle(tasks)
    for e, arm in tasks:
        ask(e, arm, request(e, arm, notes[e.family, e.pair, e.side]))
    return data


def identity(port, weights, *, panel_digest=None):
    build = check_server(port, weights)
    digest = sha256()
    with weights.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return dict(server=build, model=digest.hexdigest(), panel=panel_digest or hash_value(protocol.manifest()),
                slots=1, context=8192)


def collect(label, port, weights, out, spec, *, run_calls=collection, panel_digest=None):
    if out.exists():
        raise FileExistsError(out)
    meta = identity(port, weights, panel_digest=panel_digest)
    if meta["model"] != spec["models"][label] or meta["server"] != "b1-f174553e1":
        raise ValueError("model or build differs from study")
    dest = out.with_suffix(".partial")
    dest.mkdir(parents=True, exist_ok=True)
    mark = dest / "identity.json"
    head = dict(label=label, identity=meta, design=hash_value(spec))
    if not mark.exists() and not any(dest.iterdir()):
        save(mark, head)
    if read(mark) != head:
        raise ValueError("changed collection")
    count = 0

    def call(tag, payload):
        nonlocal count
        file = dest / (tag + ".json")
        digest = hash_value(payload)
        if not file.exists():
            if check_server(port, weights) != meta["server"]:
                raise ValueError("server changed")
            start = perf_counter()
            result = complete(port, payload)
            elapsed = round(1000 * (perf_counter() - start))
            choice = result["choices"][0]
            usage = {k: result["usage"][k] for k in ("prompt_tokens", "completion_tokens")}
            answer = dict(content=choice["message"]["content"], finish=choice["finish_reason"],
                          usage={**usage, "elapsed_ms": elapsed})
            save(file, dict(request=digest, record=answer))
        cached = read(file)
        if cached["request"] != digest:
            raise ValueError("request differs at " + tag)
        count += 1
        if count % 32 == 0:
            print(label, count, flush=True)
        return cached["record"]

    data = run_calls(label, call)
    if identity(port, weights, panel_digest=panel_digest) != meta:
        raise ValueError("model changed")
    save(out, dict(**head, rows=data))


def verify(archive, label, spec, *, run_calls=collection):
    meta = dict(server="b1-f174553e1", model=spec["models"][label],
                panel=hash_value(protocol.manifest()), slots=1, context=8192)
    rows = iter(archive["rows"])

    def call(tag, payload):
        item = next(rows, None)
        if not item or item["tag"] != tag or item["request"] != hash_value(payload):
            raise ValueError("missing or altered call " + tag)
        return item["record"]

    expected = dict(label=label, identity=meta, design=hash_value(spec), rows=run_calls(label, call))
    if canonical(archive) != canonical(expected):
        raise ValueError("incorrect model identity or response log")
    return {r["tag"]: r["record"] for r in expected["rows"]}
