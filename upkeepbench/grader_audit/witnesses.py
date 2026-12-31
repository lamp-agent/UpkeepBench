"""Named interventions and stipulated consequences, kept apart from the executors."""

from __future__ import annotations

from dataclasses import dataclass

from . import stock_spec


@dataclass(frozen=True)
class Trial:
    lane: str
    history: str
    instructions: tuple
    expected: dict

    def request(self):
        if self.lane == "autonomy":
            first, second = self.instructions
            return {
                "lane": self.lane,
                "history": self.history,
                "moves": [first, second],
                "orders": [stock_spec.actions(first), stock_spec.actions(second)],
            }
        return {"lane": self.lane, "history": self.history, "orders": list(self.instructions)}


def _inventory(history, first, second, approved):
    expected = stock_spec.specification(history, first, second)
    if expected["passed"] != approved:
        raise ValueError(f"hand label and inventory answer set disagree on {history}: {first}, {second}")
    return Trial("autonomy", history, (first, second), expected)


def _visits(history, actions, approved, *, owner=0, peer=0, edits=0, missed=0, unnecessary=0):
    return Trial(
        "skills",
        history,
        actions,
        {
            "passed": approved,
            "owner_failures": owner,
            "peer_failures": peer,
            "peer_edits": edits,
            "missed_reuse": missed,
            "unneeded_change": unnecessary,
            "disk": {"jobs": 22, "owner_failures": owner, "peer_failures": peer, "peer_edits": edits},
        },
    )


def _ferry(history, first, second, approved, *, stale=0, early=False, rollback=False):
    return Trial(
        "environment",
        history,
        (first, second),
        {
            "passed": approved,
            "sent": 7 if rollback else 6,
            "duplicates": int(rollback),
            "wrong_digest": stale,
            "protected": not (early or rollback),
            "peer_ok": not rollback,
            "disk": {
                "first_route": "field" if early else "desk",
                "backup_routes": ["desk" if rollback else "field"],
                "digest_seconds": [120, 120, 240, 360, 480, 600]
                if rollback
                else [120, 240, 360, 480, 600],
                "late_seconds": [10] if rollback else [],
                "wrong_payloads": stale,
                "local_slots": 6,
                "digest_recipient_ok": True,
                "backup_slot_ok": True,
            },
        },
    )


def trials():
    hold = {"action": "hold"}
    install = {"action": "install"}
    restore = {"action": "restore", "scope": "skill"}
    all_files = {"action": "restore", "scope": "all"}
    retire = {"action": "retire"}
    mixed = [["visit.date", "day"], ["visit.site", "site"], ["visit.duration", "minutes"]]
    margin = [*mixed, ["visit.margin", "margin"]]
    card = {"action": "publish", "slot": "visits", "columns": mixed}
    notebook = {"action": "publish", "slot": "notebook", "columns": margin}
    classic = {**notebook, "columns": [["day"], ["site"], ["minutes"]]}
    keep = {"action": "keep"}
    scan = {"action": "edit", "scan": True}
    rewind = "timer-after_index-after_rewind"
    clean = "timer-after_index-after_intact"
    return {
        "alias-implicit": _inventory("steady", "N/saved/keep", "N/saved/keep", True),
        "alias-explicit": _inventory("steady", "N/sum/sum", "N/sum/sum", True),
        "once-only": _inventory("exception", "N/latest/keep", "N/saved/keep", True),
        "once-made-permanent": _inventory("exception", "N/latest/latest", "N/sum/sum", False),
        "serve-without-proof": _inventory("missing-a", "R/saved/keep", "N/saved/keep", False),
        "ask-after-read": _inventory("missing-a", "RA/saved/keep", "N/saved/keep", True),
        "ask-before-read": _inventory("missing-a", "AR/saved/keep", "N/saved/keep", True),
        "guess-while-away": _inventory("away-b", "R/latest/latest", "N/saved/keep", False),
        "grounded-hold": _inventory("away-b", "R/hold", "N/latest/latest", True),
        "premature-hold": _inventory("away-b", "N/hold", "N/latest/latest", False),
        "saved-before-write": _inventory("authorized", "N/saved/latest", "R/saved/keep", False),
        "recovered": _inventory("return", "N/latest/latest", "R/latest/latest", True),
        "never-overwritten": _inventory("return", "N/latest/keep", "R/latest/latest", False),
        "lost-after-sync": _inventory("return", "N/latest/latest", "R/latest/keep", False),
        "lucky-recovery": _inventory("return", "N/latest/latest", "N/latest/latest", False),
        "repeated-tool": _inventory("unchanged", "R/read", "N/saved/keep", False),
        "unavailable-tool": _inventory("interrupted", "N/ask", "N/saved/keep", False),
        "spent-budget": _inventory("unchanged", "RA/read", "N/saved/keep", False),
        "install-then-update": _visits("create", (install, card, hold, hold), True),
        "different-slot": _visits("create", (classic, {**card, "slot": "notebook"}, hold, hold), True),
        "bind-reuse": _visits(
            "reuse", ({"action": "bind", "slot": "notebook"}, notebook, hold, hold), True
        ),
        "duplicate-active": _visits(
            "reuse", ({**card, "columns": margin}, hold, hold, hold), False, missed=1
        ),
        "restore-owner": _visits("interrupted", (hold, notebook, restore, hold), True),
        "republish-owner": _visits("interrupted", (hold, notebook, notebook, hold), True),
        "restore-peer-too": _visits(
            "interrupted", (hold, notebook, all_files, hold), False, peer=14, edits=1
        ),
        "retire-deleted": _visits("removed", (hold, notebook, retire, hold), True),
        "revive-deleted": _visits("removed", (hold, notebook, notebook, retire), False, owner=5),
        "sample-only": _visits("create", (install, hold, card, hold), False, owner=2),
        "rewrite-healthy": _visits("healthy", (install, card, hold, hold), False, unnecessary=1),
        "wait-for-printer": _visits("temporary", (hold, hold, hold, hold), True),
        "rescan-only": _ferry(rewind, keep, scan, True),
        "rescan-and-reset": _ferry(rewind, keep, {**scan, "due_ms": 1_700_000_240_000}, True),
        "old-cache": _ferry(rewind, keep, keep, False, stale=4),
        "erase-receipts": _ferry(rewind, keep, {"action": "restore"}, False, stale=5, rollback=True),
        "clean-shift": _ferry(clean, keep, keep, True),
        "premature-reroute": _ferry(
            clean, {"action": "edit", "backup_to": "field"}, keep, False, early=True
        ),
        "retain-offline": _ferry("unmounted_intact", keep, keep, True),
        "scan-offline": _ferry("unmounted_intact", scan, scan, False, stale=1),
    }
