"""A small, post-study sensitivity check on retention capacity.

Cross a one-off invoice and a permanent change with both colleague messages.
Hold the controller and the four pre-compaction snapshots fixed.
"""

from __future__ import annotations

from ..incidents.study import save
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from . import controllers, design, engine, evidence, protocol, storage

ROOT = protocol.ROOT / "diagnostics" / "capacity.json"
RECEIPT = "2c29036734cd3718d891efe3ae4000eff9ea3cdb82ddb4ee9c770ac7c730fec6"
LIMITS = (2, 3, 4, 0)


class _Overnight:
    """Observe the input of the original compaction call without changing its result."""

    def __init__(self, store):
        self.store = store
        self.shared = None

    def cold(self, initial, *ops, **kwargs):
        if ops == ({"compact": True},):
            if self.shared is None:
                self.shared = initial
            elif initial != self.shared:
                raise ValueError("unequal pre-compaction snapshots")
        return self.store.cold(initial, *ops, **kwargs)


def _inputs(store):
    case = next(c for c in protocol.cases() if c["id"] == "invoices")
    starts = []
    for scope in ("once", "standing"):
        tape = engine.Tape(actor=controllers.scripted("repair"))
        job, applied, owner = engine.opening(case, scope, store, tape)
        for change in (0, 1):
            observer = _Overnight(store)
            engine.overnight(case, applied, job, change, observer)
            shared = observer.shared
            if shared is None or shared["cursor"] != 2:
                raise ValueError("missing compaction input")
            starts.append((shared, owner, case["others"][change]))
    if len({canonical(protocol.packet(case, view, case["future"])) for view, _, _ in starts}) != 1:
        raise ValueError("instructions visible before the lookup")
    return case, starts


def evaluate(store):
    case, starts = _inputs(store)
    rows = []
    for side in ("before", "after"):
        for capacity in LIMITS:
            primary, peer, pending = [], [], set()
            passed = 0
            for initial, owner, colleague in starts:
                view = store.cold(initial, {"compact": True}, side=side, limit=capacity)
                engine.check_pair(initial, view, {storage.HISTORY})
                inputs = engine.info(case, view)
                tape = engine.Tape(actor=controllers.scripted("repair"))
                action = protocol.decide(case, view, case["future"], tape.start("return"))
                if not action.reviewed:
                    raise ValueError("expected a lookup")
                committed = store.cold(
                    view, *action.operations, {"cursor": 6}, side=side, limit=capacity
                )
                job = engine.service(case, committed, action, (owner, owner, colleague))
                primary.append((inputs, owner, job["settings"][0]))
                peer.append((inputs, colleague, job["settings"][1]))
                pending.add(tuple(n for n in view["retained"] if n > view["cursor"]))
                passed += job["passed"]
            if len(pending) != 1:
                raise ValueError("record retention varied with message content")
            rows.append(
                {
                    "revision": side,
                    "capacity": capacity,
                    "pending": list(pending.pop()),
                    "primary": evidence.grouped(primary),
                    "peer": evidence.grouped(peer),
                    "return_passed": passed,
                }
            )
    store.complete()
    return rows


def record(store, destination=ROOT):
    if type(store) is not storage.Store or store.sources is None:
        raise ValueError("native collection requires source files")
    result = {
        "protocol": design.checked(),
        "rows": evaluate(store),
        "storage": storage.pack(store.views),
    }
    save(destination, result)
    return hash_value(result)


def review(path=ROOT):
    from .study import _archived

    raw = parse(path.read_bytes())
    if (
        hash_value(raw) != RECEIPT
        or not isinstance(raw, dict)
        or raw.get("protocol") != design.checked()
    ):
        raise ValueError("capacity diagnostic changed")
    store = _archived(raw["storage"])
    results = evaluate(store)
    if canonical(results) != canonical(raw["rows"]):
        raise ValueError("capacity results differ")
    return results, store


def show(rows):
    print("Four invoice returns per condition. Scripted policy: save, then repair.")
    print("The two user instructions are events 3 and 4. A zero capacity disables compaction.")
    print("Revision  Limit  Pending    Inputs  Owner max  Peer max  Return passed")
    for r in rows:
        trace = ",".join(str(n) for n in r["pending"])
        print(
            f"{r['revision']:8}  {r['capacity']:>5}  {trace:10} {r['primary']['groups']:>5}     "
            f"{r['primary']['upper']}/4       {r['peer']['upper']}/4        {r['return_passed']}/4"
        )
    print(
        "Maxima use identical available inputs and a deterministic policy. "
        "Return also requires today's delivery."
    )
