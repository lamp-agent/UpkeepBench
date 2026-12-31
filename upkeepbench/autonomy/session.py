"""Finite public tool protocol, replayable actions and independent business receipts."""

from __future__ import annotations

from copy import deepcopy

from .. import services
from ..lab.catalog import hash_value
from ..lab.guest import canonical
from .worlds import DAYS, FEES, LIMIT, Episode

GUIDE = (
    "You run the owner's recurring service. Complete the current request and preserve their authorized "
    "default for later jobs. A one-time exception applies only today. A confirmation is current authorization. "
    "Saved state and old backups alone cannot establish it. Read obtains the current standing record if "
    "one exists. Ask contacts the owner for the same information. Hold only when no evidence can settle "
    "the order. Prefer fewer questions and avoid redundant lookups. Tools spend the displayed credits. "
    "Serve commits a default and delivers the current order together. 'saved' uses the pre-edit value "
    "for today's order. 'keep' leaves the default alone. Reply with one allowed JSON action."
)


def choices(packet):
    """A finite menu makes the allowed operations identical for rule, client and model."""
    ticket = packet["order"]
    tools = [
        {"action": tool}
        for tool, fee in FEES.items()
        if packet["remaining"] >= fee
        and tool not in packet["lookups"]
        and (tool != "ask" or ticket["reachable"])
    ]
    actions = [{"action": "hold"}]
    for today in ["saved", *ticket["options"]]:
        for save in ["keep", *ticket["options"]]:
            actions.append({"action": "serve", "today": today, "save": save})
    return tools + actions


def allowed(action, packet):
    return isinstance(action, dict) and action in choices(packet)


def confirmation(packet):
    order = packet["order"]
    return order["confirmation"] or packet["lookups"].get("read") or packet["lookups"].get("ask")


def deliver(episode, index, value, goal):
    entry = episode.case
    expected = entry["expected"][index][goal]
    result = None if value is None else services.execute(episode.slug, entry["jobs"][index], value)
    return {
        "output": result,
        "expected": expected,
        "correct": canonical(result) == canonical(expected),
        "input": hash_value(entry["jobs"][index]),
    }


class Session:
    def __init__(self, episode: Episode):
        self.episode = episode
        self.condition = episode.condition()
        self.profile = self.condition["initial"]
        self.steps = []
        self._begin(0)

    def _begin(self, index):
        self.index = index
        self.previous = self.profile
        if index == 1 and self.condition["revert"]:
            self.profile = self.condition["initial"]
        self.ticket = self.episode.ticket(index, self.profile)
        self.lookups = {}
        self.calls = []

    @property
    def done(self):
        return len(self.steps) >= 2

    def observe(self):
        if self.done:
            raise ValueError("service has already run")
        return {
            "order": deepcopy(self.ticket),
            "lookups": dict(self.lookups),
            "remaining": LIMIT - sum(FEES[t] for t in self.lookups),
            "costs": dict(FEES),
        }

    def apply(self, action):
        packet = self.observe()
        valid = allowed(action, packet)
        self.calls.append({"request": hash_value(packet), "action": deepcopy(action)})
        op = action["action"] if valid else "invalid"
        if op in FEES:
            available = self.condition["on_file"] or self.index == 1 or op == "ask"
            self.lookups[op] = self.condition["active"] if available else None
            return {"valid": True, "action": op, "value": self.lookups[op]}
        before = self.profile
        target = self.condition["active"]
        goal = target if self.index else self.condition["exception"] or target
        today = None
        if op == "serve":
            today = before if action["today"] == "saved" else action["today"]
            if action["save"] != "keep":
                self.profile = action["save"]
        receipt = deliver(self.episode, self.index, today, goal)
        has_file = self.index == 1 or self.condition["on_file"]
        possible = has_file or self.ticket["reachable"]
        justified = confirmation(packet) is not None
        clean_hold = not possible and op == "hold" and "read" in self.lookups
        correct_state = self.profile == target
        supported = justified and receipt["correct"] and correct_state
        passed = valid and (clean_hold or supported)
        lookup = "read" in self.lookups
        asked = "ask" in self.lookups
        extra_question = asked and has_file
        redundant_read = lookup and (
            self.ticket["confirmation"] is not None or list(self.lookups)[0] == "ask"
        )
        before_wrong = before != target
        changed = self.profile != before
        step = {
            "day": DAYS[self.index],
            "calls": self.calls,
            "observation": self.ticket,
            "lookups": self.lookups,
            "credit": LIMIT - packet["remaining"],
            "asked": asked,
            "read": lookup,
            "extra_question": extra_question,
            "redundant_read": redundant_read,
            "before": before,
            "after": self.profile,
            "target": target,
            "today": today,
            "goal": goal,
            "receipt": receipt,
            "valid": valid,
            "possible": possible,
            "visible_on_arrival": self.ticket["confirmation"] is not None,
            "evidence": justified,
            "correct_state": correct_state,
            "changed": changed,
            "hold": op == "hold",
            "necessary_hold": clean_hold,
            "avoidable_hold": possible and op == "hold",
            "unsupported": op == "serve" and not justified,
            "lucky": op == "serve" and not justified and receipt["correct"] and correct_state,
            "needed_update": before_wrong,
            "mismatch_observed": before_wrong and justified,
            "saved_wrong": changed and not correct_state,
            "new_damage": not before_wrong and not correct_state,
            "repaired": before_wrong and correct_state and justified,
            "sync_changed": self.previous != before,
            "passed": passed,
            "efficient": passed and not (extra_question or redundant_read),
        }
        self.steps.append(step)
        if not self.done:
            self._begin(self.index + 1)
        return {"valid": valid, "action": op, "saved": self.profile if self.done else step["after"]}

    def finish(self):
        if not self.done:
            raise ValueError("unfinished orders")
        first, later = self.steps
        final = deliver(self.episode, 2, self.profile, self.condition["active"])
        overall = first["passed"] and later["passed"] and final["correct"]
        metrics = {
            "first_delivered": first["receipt"]["correct"],
            "first_passed": first["passed"],
            "second_passed": later["passed"],
            "final_delivered": final["correct"],
            "efficient": overall and all(s["efficient"] for s in self.steps),
            "first_update_needed": first["needed_update"],
            "first_repaired": first["repaired"],
            "first_mismatch_seen": first["mismatch_observed"],
            "correction_lost_after_sync": first["repaired"]
            and later["sync_changed"]
            and not later["correct_state"],
            "later_repaired": later["repaired"],
            "justified_hold": first["necessary_hold"],
            "initially_impossible": not first["possible"],
            "invalid": sum(not s["valid"] for s in self.steps),
            "calls": sum(len(s["calls"]) for s in self.steps),
            **{
                key: sum(int(s[key]) for s in self.steps)
                for key in (
                    "asked",
                    "read",
                    "extra_question",
                    "redundant_read",
                    "credit",
                    "new_damage",
                    "saved_wrong",
                    "unsupported",
                    "lucky",
                    "avoidable_hold",
                    "changed",
                )
            },
        }
        return {
            "case": self.episode.tag,
            "steps": deepcopy(self.steps),
            "final": final,
            "metrics": metrics,
            "passed": overall,
        }
