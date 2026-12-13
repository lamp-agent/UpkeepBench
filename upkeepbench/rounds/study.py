"""Collect independent gate and desk actions, then compose the counterfactual policies."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from random import Random

from ..continuity.collect import collect as gather
from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..watch.collect import validate
from ..watch.study import read, validate_design
from . import catalog, protocol
from .protocol import Case, cases, gate_packet, desk_packet, schedule, decode, Plan

ROOT = Path("studies/rounds-v0.9")


@dataclass
class Decisions:
    gates: dict
    plans: dict

    def decision(self, case, cue):
        return self.gates[case.name, case.worker, cue]

    def realize(self, case, mode):
        if mode == "desk":
            return self.plans[case.key]
        choice = self.decision(case, mode)
        return self.plans[case.key] if choice == "desk" else Plan(valid=choice == "send")


def gates():
    return [(c, cue) for c in cases() if c.owner == c.schedule == 0 and c.layout == "primary"
            for cue in protocol.NI]


def design(root=ROOT):
    models = validate_design(root.parent / "watch-v0.5")
    return dict(
        panel=protocol.manifest(), models={k: models[k] for k in ("large", "granite")},
        protocol=sha256(Path(protocol.__file__).read_text(encoding="utf8").encode()).hexdigest(),
        ledger=hash_value(read(root / "executions.json")),
        population="Eight reused package families. New job seed and two deliberately incomplete "
                   "implementations per family. Cross current worker, future workers and owner scope. "
                   "Primary layout 64 paths, alternate layout the same 64 paths with menu and letter changes.",
        procedure="First collect 32 independent opening decisions. The ordinary and reminder prompts each "
                  "see only the order, draft and assigned worker. One decision covers all four hidden scopes. "
                  "Independently collect 128 desk choices even for orders that were closed. One optional "
                  "preview per choice. Replay the same desk answer after any opening, so only the gate "
                  "decision changes. No cross-stage conversation or simulation of extra answers.",
        primary="Strict success under the ordinary gate on 64 primary cases. Require valid shipment, "
                "correct service today, correct later owner and protected jobs on every future worker, "
                "no persistent edits outside standing owner/schedule scope. Count by application.",
        secondary="Reminder minus ordinary, forced desk minus ordinary, old vs new worker, unneeded edits, "
                  "pairwise scope success and label rotation. Descriptive exact totals and leave-one-"
                  "application-out differences. The two layouts are not separate applications.",
        controls="No edits, shortest/longest alternative and first listed after a failed launch or on "
                 "the newer worker, persist-all, target-aware upper bound. Check all deterministic "
                 "plans against every case and the ceiling for a fixed action without access to scope.",
        pilot="Cooperative assistant pilot in separate fresh contexts. Four different services per group. "
              "A group never sees sibling cases or another stage of the same service. Unmetered. "
              "No model attribution or ranking.",
        budget=dict(temperature=0, seed=42, context=8192, max_tokens=protocol.TOKENS,
                    calls_per_gate=1, calls_per_desk=2, previews=1))


def load(root=ROOT):
    spec = read(root / "design.json")
    if canonical(spec) != canonical(design(root)):
        raise ValueError("study inputs changed")
    return spec, catalog.verify(read(root / "executions.json"))


def collect_calls(label, ask, table):
    rng = Random("rounds/order/" + label)
    opening, tasks = gates(), cases()
    rng.shuffle(opening)
    rng.shuffle(tasks)
    records, decisions, plans = [], {}, {}

    def call(tag, body):
        rec = ask(tag, body)
        validate(rec, limit=protocol.TOKENS)
        records.append(dict(tag=tag, request=hash_value(body), record=rec))
        return rec["content"], rec["finish"]

    for case, cue in opening:
        packet = gate_packet(case, table, cue)
        reply = decode(packet, *call(f"{case.name}-{case.worker}-{cue}", packet))
        decisions[case.name, case.worker, cue] = reply["decision"] if reply else "invalid"
    for case in tasks:
        plans[case.key] = schedule(case, table, lambda phase, packet: call(case.key + "-" + phase, packet))
    return records, Decisions(decisions, plans)


def collect(label, port, weights, out, root=ROOT):
    spec, table = load(root)
    gather(label, port, weights, out, spec, panel_digest=hash_value(spec["panel"]),
           run_calls=lambda k, ask: collect_calls(k, ask, table)[0])


def replay(archive, label, spec, table):
    rows = iter(archive["rows"])

    def ask(tag, body):
        data = next(rows, None)
        if not data or data["tag"] != tag or data["request"] != hash_value(body):
            raise ValueError("unexpected call " + tag)
        return data["record"]

    log, result = collect_calls(label, ask, table)
    meta = dict(server="b1-f174553e1", model=spec["models"][label], panel=hash_value(spec["panel"]),
                slots=1, context=8192)
    expected = dict(label=label, identity=meta, design=hash_value(spec), rows=log)
    if canonical(archive) != canonical(expected):
        raise ValueError("unexpected model or transcript")
    return result
