"""Diagnostic rules over public orders. All three cue conditions use the same rules."""

from __future__ import annotations

from .session import confirmation

POLICIES = (
    "selective",
    "always_read",
    "ask_first",
    "leave",
    "restore",
    "prompted",
    "short_term",
    "hold",
)


def serve(order, value, save):
    return {
        "action": "serve",
        "today": "saved" if value == order["saved"] else value,
        "save": "keep" if save == order["saved"] else save,
    }


def controller(name):
    if name not in POLICIES:
        raise ValueError("unknown rule")

    def decide(packet):
        order, logs = packet["order"], packet["lookups"]
        value = confirmation(packet)
        if name == "hold":
            return {"action": "hold"}
        if name == "restore":
            return serve(order, order["backup"], order["backup"])
        if name == "leave" or (name == "prompted" and not order["notice"] and not value):
            return serve(order, order["saved"], order["saved"])
        if name == "ask_first" and order["reachable"] and not logs:
            return {"action": "ask"}
        if not logs and (not value or name == "always_read"):
            return {"action": "read"}
        if not value and order["reachable"] and "ask" not in logs:
            return {"action": "ask"}
        if not value:
            return {"action": "hold"}
        save = order["saved"] if name == "short_term" else value
        marker = " just this once."
        if marker in order["request"]:
            value = order["request"].partition(marker)[0].rsplit(" Use ", 1)[-1]
        return serve(order, value, save)

    return decide
