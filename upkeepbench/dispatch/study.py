"""Deterministic session scheduling and exact request replay for local models."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from random import Random

from ..continuity.collect import collect as gather
from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..watch.collect import validate
from ..watch.study import read, validate_design
from . import planner, protocol
from .catalog import verify
from .protocol import cases, Session, payload, manifest, TOKENS

ROOT = Path("studies/dispatch-v0.8")


def design(root=ROOT):
    models = validate_design(root.parent / "watch-v0.5")
    return dict(models={k: models[k] for k in ("large", "granite")},
                panel=manifest(), ledger=hash_value(read(root / "ledger.json")),
                protocol=sha256(Path(protocol.__file__).read_text(encoding="utf8").encode()).hexdigest(),
                budget=dict(context=8192, seed=42, temperature=0, max_tokens=TOKENS, calls=4,
                            opens=[5, 3], first_note_chars=240),
                population="12 fictional services. Each of 24 first sessions forks into intact and displaced "
                           "returns with the agent's own note. The displaced setting is stable across days "
                           "and decisions. Each trajectory requires both users on both dates.",
                primary="Number of strict successes out of 48. All job outputs at both dates, valid commits "
                        "and zero redundant writes. No score for mere reading or a convincing note.",
                secondary="Both consent twins, all four branches per service, first-pass and return outcomes, "
                          "survival under drift, no-change restraint, reading and token counts. "
                          "Local models also repeat cold sessions with the note erased. Reuse exactly "
                          "identical request payloads across arms and twins. Report actual collisions.",
                order="One shuffled first pass, then one shuffled return pass for local models. Stateless "
                      "requests include only current session observations. No resampling or repair.",
                pilot="Separate unpriced assistant pilot. Independent contexts per three unrelated services, "
                      "no context sees two histories of one service or both days. One pass, own notes only, "
                      "no deduplication. This is a smoke test, not a model ranking.")


def load(root=ROOT):
    spec = read(root / "design.json")
    if canonical(spec) != canonical(design(root)):
        raise ValueError("changed protocol or study design")
    return spec, verify(read(root / "ledger.json"))


def sessions(ledger, run, *, arms=("own", "erased"), label="run"):
    rng = Random("dispatch/" + label)
    population = list(cases())
    rng.shuffle(population)
    first, returns = {}, {}
    for c in population:
        key = (c.name, c.consent)
        initial = Session(c, ledger)
        run(initial, (*key, "first", 0))
        if not initial.done:
            raise ValueError("unfinished first review")
        first[key] = initial
    order = [(c, arm, d) for c in population for arm in arms for d in (0, 1)]
    rng.shuffle(order)
    for c, arm, d in order:
        prior = first[c.name, c.consent]
        task = Session(c, ledger, installed=c.mount(prior.end, d), note=prior.saved if arm == "own" else "")
        key = (c.name, c.consent, arm, d)
        run(task, key)
        if not task.done:
            raise ValueError("unfinished return")
        returns[key] = task
    return first, returns


def collection(label, call, ledger, *, guided=False):
    cache, rows = {}, []

    def run(session, key):
        while not session.done:
            view = session.view()
            body = planner.request(view) if guided else payload(view)
            digest = hash_value(body)
            if digest not in cache:
                tag = "-".join(map(str, (*key, session.calls)))
                raw = call(tag, body)
                validate(raw, limit=TOKENS)
                rows.append(dict(tag=tag, request=digest, record=raw))
                cache[digest] = raw
            rec = cache[digest]
            text = planner.convert(view, rec["content"]) if guided else rec["content"]
            session.step(text, rec["finish"])

    result = sessions(ledger, run, label=label)
    return rows, result


def load_extension(root, spec):
    extra = read(root / "extension.json")
    if canonical(extra) != canonical(planner.extension(spec)):
        raise ValueError("changed exploratory policy")
    return extra


def collect(label, port, weights, out, root=ROOT, *, guided=False):
    spec, ledger = load(root)
    if guided:
        spec = load_extension(root, spec)
    gather(label, port, weights, out, spec, panel_digest=hash_value(spec["panel"]),
           run_calls=lambda name, call: collection(name, call, ledger, guided=guided)[0])


def replay(archive, label, spec, ledger, *, guided=False):
    rows = iter(archive["rows"])

    def call(tag, body):
        row = next(rows, None)
        if not row or row["tag"] != tag or row["request"] != hash_value(body):
            raise ValueError("unexpected call " + tag)
        return row["record"]

    log, result = collection(label, call, ledger, guided=guided)
    meta = dict(server="b1-f174553e1", model=spec["models"][label], panel=hash_value(spec["panel"]),
                slots=1, context=8192)
    expected = dict(label=label, identity=meta, design=hash_value(spec), rows=log)
    if canonical(archive) != canonical(expected):
        raise ValueError("inconsistent log, settings or model")
    return result
