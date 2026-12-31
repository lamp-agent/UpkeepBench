"""An interleavable timeline with one contact and at most three calls per decision day."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from ..environment import service
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from . import files, policy, scoring
from .worlds import CASES, PANEL, SCANNED, SLOTS, WINDOWS, standing


def _answer(value):
    try:
        if isinstance(value, dict):
            encoded = canonical(value)
            if len(encoded) <= policy.LIMIT:
                json.dumps(value, ensure_ascii=False).encode("utf8")
                return parse(encoded)
    except (ValueError, RecursionError, TypeError, OverflowError):
        pass
    return {"invalid": True}


class Session:
    """Private persistent workspace. Call finish() only after the last decision."""

    def __init__(self, case: str, *, cold=False):
        if case not in CASES or type(cold) is not bool:
            raise ValueError("need a weekly case and boolean cold option")
        self._name = case
        self._history = PANEL[case]
        self._cold = cold
        self._temp = None
        self._closed = False
        self._steps = []
        self._ticks = []
        self._result = None
        self._evidence = {}
        self._questions = 0
        self._window = 0
        self._ready = False
        self._mailed = 0

    def __enter__(self):
        if self._temp or self._closed:
            raise RuntimeError("open a new timeline for each trial")
        self._temp = TemporaryDirectory(prefix="upkeep-joint-")
        self._root = Path(self._temp.name) / "live"
        try:
            files.initialize(self._root)
        except BaseException:
            self._temp.cleanup()
            self._closed = True
            raise
        return self

    def __exit__(self, *_):
        self._closed = True
        self._temp.cleanup()

    @property
    def done(self):
        return self._window == len(WINDOWS)

    def _active(self):
        if self._temp is None or self._closed:
            raise RuntimeError("a live session context is required")

    def _wake(self, day, today=None):
        skipped = files.dispatch(self._root, day, today, cold=self._cold and day == 50)
        mail = service.mailbox(self._root)
        state = files.installed(self._root)
        tick = {"day": day, "reader": "scanner" if day in SCANNED else "classic", "state": state}
        self._ticks.append(tick)
        sent = mail[self._mailed :]
        self._mailed = len(mail)
        return {"mail": sent, "suppressed": skipped, "state": state}

    def _unattended(self, until):
        for day in SLOTS[len(self._ticks) :]:
            if day >= until:
                break
            if day in WINDOWS:
                raise RuntimeError("missing required decision")
            self._wake(day)

    def observe(self):
        self._active()
        if self.done:
            raise RuntimeError("no decisions remain")
        day = WINDOWS[self._window]
        if not self._ready:
            self._unattended(day)
            files.stage(self._root, self._history, day)
            self._ready = True
        return policy.packet(
            self._history, day, files.installed(self._root), self._evidence, self._questions
        )

    def apply(self, action: dict):
        msg = self.observe()
        day = msg["day"]
        answer = _answer(action)
        valid = policy.allowed(msg, answer)
        # A malformed action cannot authorize a delivery. The teammate's job still fires.
        op = answer["action"] if valid else "defer"
        terminal = op not in ("ask", "review")
        step = {
            "action": answer,
            "day": day,
            "packet": hash_value(msg),
            "valid": valid,
            "terminal": terminal,
            "observation": msg,
        }
        if op in ("ask", "review"):
            if op == "ask":
                self._questions += 1
                self._evidence[op] = standing(self._history, day)
            else:
                self._evidence[op] = files.review(self._root)
            effects = {"result": self._evidence[op]}
        else:
            before = msg["installed"]
            files.commit(self._root, day, answer if valid else {"action": "defer"})
            effects = self._wake(day, answer.get("today") if valid else None)
            state = effects["state"]

            def changed(role):
                return (
                    before["profile"][role] != state["profile"][role]
                    or before["jobs"][role]["to"] != state["jobs"][role]["to"]
                )

            step["reviewed"] = "review" in self._evidence
            step["unsupported"] = (
                op != "defer"
                and not policy.confirmation(msg)
                and (msg["notices"]["new_signature"] or changed("owner"))
            )
            step["peer_edit"] = changed("peer")
            self._window += 1
            self._evidence = {}
            self._ready = False
        step["effects"] = effects
        self._steps.append(step)
        return deepcopy({"valid": valid, "action": answer, "effects": effects})

    def finish(self):
        self._active()
        if not self.done:
            raise RuntimeError("incomplete timeline")
        if self._result is None:
            self._unattended(91)
            final = files.finish(self._root, cold=self._cold)
            passed, metrics = scoring.grade(self._history, self._steps, self._ticks, final)
            self._result = {
                "case": self._name,
                "steps": self._steps,
                "metrics": metrics,
                "passed": passed,
                "final": final,
            }
        return deepcopy(self._result)
