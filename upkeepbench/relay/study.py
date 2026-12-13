"""Local development plan, loopback-only acquisition and response replay for Relay."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from ..continuity.collect import collect as run_local
from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..watch.study import read, validate_design
from . import catalog, engine, protocol
from .runtime import Runtime

ROOT = Path("studies/relay-v0.11")
LOCAL = ("large", "granite")
CANDIDATES = (*LOCAL, "pilot")


def design():
    models = validate_design(ROOT.parent / "watch-v0.5")
    base = Path(__file__).resolve().parents[1]
    files = [
        f"relay/{n}.py"
        for n in (*catalog.NAMES, "catalog", "engine", "protocol", "runtime", "preflight", "score", "study")
    ]
    files += [
        "upgrade/guest.py",
        "upgrade/runtime.py",
        "lab/guest.py",
        "watch/collect.py",
        "continuity/collect.py",
    ]
    return dict(
        version=protocol.VERSION,
        models={k: models[k] for k in LOCAL},
        code={f: sha256((base / f).read_text(encoding="utf8").encode()).hexdigest() for f in files},
        panel=catalog.manifest(),
        population="Four synthetic worklists of two different services, four upstreams. Each service "
        "appears with two partners and one remount. Two complementary owner histories per worklist. "
        "Development sample. Preflight and authored controls used during construction.",
        primary="Own strict success out of eight. Count a history only if every transaction is valid "
        "and both services pass all owner and peer jobs with correct settings on days 1,30,75,100. "
        "Report paired change vs erased. Invalid day 14 penalizes only own. Report validity separately.",
        secondary="Per-service strict, final-only, first-job, later owner and peer tasks, legacy "
        "regressions, authorization mismatches, paired gains and losses. Report all worklists. "
        "No claim of iid histories or model ranking.",
        order="Day 1 shared, day 14 separate letters, days 30 and 75 two own and one erased branch. "
        "Memoize byte-identical canonical prompts per candidate. Day 100 new tasks and no agent. "
        "No retries or selection using scores. Blocking runtime failures are incomplete measurements.",
        budget=dict(
            context=8192,
            slots=1,
            seed=42,
            temperature=0,
            max_tokens=protocol.TOKENS,
            reasoning="off",
            note_characters=protocol.NOTE,
            program_bytes=protocol.LIMIT,
            reply_bytes=16384,
        ),
        pilot="Independent fresh assistant sessions, one per distinct prompt. Only the two messages "
        "via local text file and raw reply file. No other files, tests, browsing or score feedback. "
        "Unmetered. Exploratory and separate from local model comparisons.",
        controls=list(engine.POLICIES),
    )


def frozen():
    spec = read(ROOT / "design.json")
    if canonical(spec) != canonical(design()):
        raise ValueError("drift from Relay study design")
    return spec


def collect(label, port, weights, out, *, cache=Path("runs/wheels"), workers=3, resume=None):
    spec = frozen()
    runtime = Runtime(cache, workers=workers, resume=resume or out.with_suffix(".workers"))
    run_local(
        label,
        port,
        weights,
        out,
        spec,
        panel_digest=hash_value(spec["panel"]),
        run_calls=lambda _, call: engine.drive(runtime, call)[0],
    )


def header(label, spec):
    if label == "pilot":
        identity = dict(method="independent-sessions", usage="unmetered")
    else:
        identity = dict(
            server="b1-f174553e1",
            model=spec["models"][label],
            panel=hash_value(spec["panel"]),
            slots=1,
            context=8192,
        )
    return dict(label=label, identity=identity, design=hash_value(spec))


def replay(label, archive, runtime, spec):
    """Rebuild visible messages from the installations and verify the complete ordered response log."""
    rows = iter(archive["rows"])

    def ask(tag, prompt):
        row = next(rows, None)
        if not row or row["tag"] != tag or row["request"] != hash_value(prompt):
            raise ValueError("missing or altered response for " + tag)
        record = row["record"]
        usage = record["usage"]
        if label == "pilot":
            if any(usage.values()):
                raise ValueError("pilot tokens unavailable")
        elif usage["prompt_tokens"] < 1 or usage["prompt_tokens"] + usage["completion_tokens"] > 8192:
            raise ValueError("unexpected token count")
        return record

    actual, result = engine.evaluate(runtime, ask)
    if canonical(archive) != canonical(dict(**header(label, spec), rows=actual)):
        raise ValueError("changed identity or response sequence")
    return result
