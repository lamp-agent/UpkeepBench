"""Post-deployment order details for the offline two-service viewer."""

from __future__ import annotations

from scripts import audit_relay
from upkeepbench.lab.guest import canonical
from upkeepbench.relay import archive, catalog


def _original(label, report, raw, ledger):
    entries = [ledger["entries"][i] for i in ledger["routes"][label]]
    return audit_relay.audit(report, entries, raw.get(label))["receipts"]


def _verify(orders, name, day, verdict):
    """Check displayed outcomes and the zero-based failure lists against the report."""
    versions = catalog.module(name).PAIR
    width = 1 if day == "1" else 2
    failures = {}
    if not orders:
        raise ValueError("missing service orders")
    for i, order in enumerate(orders):
        recorded = order["outputs"]
        if len(recorded) != width:
            raise ValueError("unexpected number of software versions")
        expected = canonical({"value": order["expected"]})
        passed = [canonical(value) == expected for value in recorded]
        if canonical(passed) != canonical(order["passed"]):
            raise ValueError("order verdict changed")
        for v, ok in enumerate(passed):
            if not ok:
                error = recorded[v].get("error", "wrong output")
                failures.setdefault(versions[v], []).append([i, error])
    if canonical(failures) != canonical(verdict["failed"]):
        raise ValueError("order list disagrees with the service verdict")
    n = sum(verdict[k] for k in ("live_jobs", "owner_hidden_jobs", "peer_jobs"))
    if len(orders) * width != n:
        raise ValueError("incomplete order coverage")


def pack(models, later):
    """Store repeated lists of orders once. Preserve the paired paths in the index."""
    raw = {
        key: archive.read(archive.ROOT / (key + ".json")) for key in archive.CANDIDATES
    }
    ledger = archive.read(archive.ROOT / "ledger.json")
    blocks, routes, keys = [], {}, {}
    for label, result in models.items():
        data = later if label == "large" else _original(label, result, raw, ledger)
        routes[label] = {}
        for row in result["rows"]:
            key = f"{row['id']}-{row['bit']}-{row['arm']}"
            routes[label][key] = {}
            for name, service in row["services"].items():
                route = routes[label][key][name] = {}
                for day, verdict in service["days"].items():
                    orders = data[key][name][day]
                    _verify(orders, name, day, verdict)
                    identity = canonical(orders)
                    if identity not in keys:
                        keys[identity] = len(blocks)
                        blocks.append(orders)
                    route[day] = keys[identity]
    return {"blocks": blocks, "routes": routes}
