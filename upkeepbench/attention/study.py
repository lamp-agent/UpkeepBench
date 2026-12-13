"""Prospective allocation calls and cross-study replay of the unchanged Rounds specialists."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from ..continuity.collect import collect as gather
from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..upgrade.collect import save
from ..watch.study import read, validate_design
from . import protocol, desks

ROOT = Path("studies/attention-v0.10")


def code_hash(name):
    path = Path(__file__).with_name(name + ".py")
    return sha256(path.read_text(encoding="utf8").encode()).hexdigest()


def design():
    models = validate_design(ROOT.parent / "watch-v0.5")
    return dict(
        models={k: models[k] for k in ("large", "granite")}, panel=protocol.manifest(),
        desk_index=desks.ROUNDS_DIGEST, frozen={k: code_hash(k) for k in
                                               ("protocol", "panel", "frontier", "desks", "study", "pilot")},
        challenge="Eight paired worklists using eight previous applications. Select costs BEFORE allocation "
                  "to force a switch in the optimal first action between a read and booking. Cross the "
                  "direction of the time change with which type of letter is decisive. Two independent "
                  "unread letters per list. Evaluate all four worlds, sharing identical observation histories.",
        primary="Sum of priority weights of strict successes over 16 natural worklists x four equiprobable "
                "worlds under the verified reference desk. Divide by total priority weight. Compare to the "
                "exact optimal adaptive policy with the same information and time. In each pair also count "
                "choosing an optimal first action at BOTH budgets. Eight paired lists are the design units.",
        accounting="All unbooked services ship the current draft with unchanged settings. Each booking "
                   "pays its full price without feedback. Each read costs one extra minute. Invalid or "
                   "truncated response ends scheduling, honoring earlier bookings. Unspent minutes expire.",
        controls="Hold, cheapest, maximum expected gain per minute, booking failed orders first, uniform "
                 "random affordable bookings, optimal fixed subset, free information, verified adaptive. "
                 "For each allocation freeze all choices then replay all 0.9 primary desk policies. "
                 "Report model-aware ceilings as retrospective upper bounds, never as the instructed task.",
        diagnostics="Reverse the menu indices or use summaries instead of raw letters in two additional "
                    "runs. Compare with primary. Also report saved and lost services, unnecessary bookings, "
                    "authority and peer regressions, and leave-one-worklist-pair-out sensitivity. "
                    "No ranking or population inference.",
        procedure="Stateless local calls, shared history cache within each board. Traverse primary, rotated "
                  "and structured in that order. A booking with no legal follow-up auto-closes. A legal "
                  "read is available even if no later booking fits. Log distinct decisions and token costs.",
        pilot="Separately collect one unmetered cooperative assistant session per primary board using the "
              "sequential pilot driver. Only the current public view and prior choices are supplied. A "
              "session can see previous branches of its own policy. No sharing across paired budgets. "
              "No attribution or comparison of model capabilities.",
        budget=dict(temperature=0, seed=42, context=8192, max_tokens=protocol.TOKENS))


def frozen(root=ROOT):
    spec = read(root / "design.json")
    if canonical(spec) != canonical(design()):
        raise ValueError("changed Attention protocol")
    return spec


def calls(ask):
    log, paths = [], {}
    for mode in protocol.MODES:
        rows, paths[mode] = protocol.run(ask, mode=mode)
        log.extend(rows)
    return log, paths


def collect(label, port, weights, out, root=ROOT):
    spec = frozen(root)
    gather(label, port, weights, out, spec, panel_digest=hash_value(spec["panel"]),
           run_calls=lambda k, ask: calls(ask)[0])


def replay(archive, label, spec):
    rows = iter(archive["rows"])

    def ask(tag, prompt):
        row = next(rows, None)
        if not row or row["tag"] != tag or row["request"] != hash_value(prompt):
            raise ValueError("wrong public history or response order")
        return row["record"]

    log, paths = calls(ask)
    identity = dict(server="b1-f174553e1", model=spec["models"][label],
                    panel=hash_value(spec["panel"]), slots=1, context=8192)
    expected = dict(label=label, identity=identity, design=hash_value(spec), rows=log)
    if canonical(expected) != canonical(archive):
        raise ValueError("inconsistent archive")
    return paths
