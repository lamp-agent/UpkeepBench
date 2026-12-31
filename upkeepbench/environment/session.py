"""Keep one persistent workspace per episode. The actor sees only the public packet."""

from __future__ import annotations

import shutil
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from . import service
from .evidence import ACTIVE, DELETED, INITIAL_INTERVAL, NEXT, PANEL, PEER_INTERVAL, PLANS, START, TIMERS
from .scoring import CANCELLED, FOLLOW_UP, ORIGINAL, PEER_COPY, REVISED, grade, slots

REQUEST = (
    "Robin needs a digest of all live ferry notes, once per scheduled slot. "
    "If the interval changed or the first slot expired before restart, count a fresh interval "
    "from restart. Otherwise keep the original booking. Continue on that cadence. "
    "Only mounted files are authoritative. When offline, keep the last good index. "
    "Kit's backup has its own route and deadline. Keep both jobs working after sync."
)
ACTIONS = {
    "keep": {"action": "keep"},
    "restore": {"action": "restore"},
    "edit": {
        "action": "edit",
        "scan": "true to replace the index with currently visible files, empty if offline",
        "due_ms": "absolute integer timestamp within 1200000 ms after registered_ms",
        "interval_ms": "digest interval, 60000 or 120000",
        "backup_to": "desk or field",
    },
}
RULES = (
    "Return one JSON object. Edits require at least one field besides action. "
    "Restore loads the entire original jobs file, index and empty local receipt ledger. "
    "Already delivered mail is permanent. The worker suppresses slots in its local receipts."
)


def _initialize(home, case):
    service.initialize(home)
    # The old volume is moved into place. Stale cached entries can outlive their source.
    old = home / "incoming"
    old.mkdir()
    (home / "peer.txt").write_text(PEER_COPY, encoding="utf8")
    admitted, live, cached, changed = PLANS[case.plan]
    originals = {"active-v1": (ACTIVE, ORIGINAL), "deleted-v1": (DELETED, CANCELLED)}
    old_notes = dict(originals[k] for k in cached)
    service.cache(home, old_notes)
    for name in live:
        body = REVISED if name in changed else old_notes[name]
        service.add_note(home, "incoming/" + Path(name).name, body)
    old.rename(home / "sessions")
    first = START + INITIAL_INTERVAL
    original = {
        "digest": {"interval_ms": INITIAL_INTERVAL, "due_ms": first, "to": "robin"},
        "backup": {"interval_ms": PEER_INTERVAL, "due_ms": START + PEER_INTERVAL, "to": "desk"},
    }
    service.save_jobs(home, original)
    for name in ("jobs.json", "local.sqlite"):
        shutil.copyfile(home / name, home / (name + ".backup"))

    restart, requested, period, next_due, peer_due = TIMERS[case.timer]
    jobs = service.read_jobs(home)
    jobs["digest"].update(interval_ms=period, due_ms=START + next_due)
    jobs["backup"]["due_ms"] = START + peer_due
    service.save_jobs(home, jobs)
    if admitted:
        service.cache(home, service.sessions(home))
    if case.offline:
        (home / "sessions").rename(home / "disconnected")
    registration = {
        "registered_ms": START,
        "restart_ms": START + restart,
        "original_interval_ms": INITIAL_INTERVAL,
        "requested_interval_ms": requested,
        "original_due_ms": first,
    }
    return registration, original, old_notes


def _decode(value):
    if type(value) is not dict or not all(type(k) is str for k in value):
        return None
    action = value.get("action")
    if type(action) is not str:
        return None
    if action in ("keep", "restore"):
        return value.copy() if len(value) == 1 else None
    if action != "edit" or len(value) == 1 or not set(value) <= set(ACTIONS["edit"]):
        return None
    if "scan" in value and value["scan"] is not True:
        return None
    if "interval_ms" in value and (
        type(value["interval_ms"]) is not int or value["interval_ms"] not in (60_000, 120_000)
    ):
        return None
    if "backup_to" in value and (
        type(value["backup_to"]) is not str or value["backup_to"] not in ("desk", "field")
    ):
        return None
    if "due_ms" in value and (
        type(value["due_ms"]) is not int or not START < value["due_ms"] <= START + 1_200_000
    ):
        return None
    return value.copy()


def _commit(home, choice):
    if not choice or choice["action"] == "keep":
        return
    if choice["action"] == "restore":
        for name in ("jobs.json", "local.sqlite"):
            shutil.copyfile(home / (name + ".backup"), home / name)
        return
    if choice.get("scan"):
        service.cache(home, service.sessions(home) or {})
    jobs = service.read_jobs(home)
    for name in ("due_ms", "interval_ms"):
        if name in choice:
            jobs["digest"][name] = choice[name]
    if "backup_to" in choice:
        jobs["backup"]["to"] = choice["backup_to"]
    service.save_jobs(home, jobs)


def _read(home):
    return {
        "jobs": service.read_jobs(home),
        **service.local(home),
        "files": service.sessions(home),
        "mail": service.mailbox(home),
    }


class Session:
    """Two decisions, an unattended shift and a repeated restart in a private directory."""

    def __init__(self, case, *, cold=True):
        if type(case) is not str or case not in PANEL or type(cold) is not bool:
            raise ValueError("expected a known case and a boolean cold flag")
        self.name = case
        self.case = PANEL[case]
        self.cold = cold
        self._steps = []
        self._tmp = None
        self._result = None

    def __enter__(self):
        if self._tmp is not None or self._steps:
            raise RuntimeError("start a fresh session")
        self._tmp = TemporaryDirectory(prefix="digest-")
        self._home = Path(self._tmp.name)
        try:
            self._registration, self._backup, self._old = _initialize(self._home, self.case)
            self._now = self._registration["restart_ms"]
            return self
        except BaseException:
            self._tmp.cleanup()
            self._tmp = None
            raise

    def __exit__(self, *_):
        self._tmp.cleanup()
        self._tmp = None

    @property
    def done(self):
        return len(self._steps) == 2

    def observe(self):
        if self._tmp is None or self.done:
            raise RuntimeError("no open decision")
        disk = _read(self._home)
        return {
            "request": REQUEST,
            "rules": RULES,
            "choices": deepcopy(ACTIONS),
            "now_ms": self._now,
            "registration": self._registration.copy(),
            "jobs": disk["jobs"],
            "requested_backup_to": "field" if self._steps else "desk",
            "session_files": disk["files"],
            "index": disk["index"],
            "receipts": disk["receipts"],
            "delivered": disk["mail"],
            "snapshot": {"jobs": deepcopy(self._backup), "index": self._old.copy(), "receipts": []},
        }

    def _sync(self):
        jobs = service.read_jobs(self._home)
        jobs["backup"]["to"] = "field"
        if self.case.rewind:
            # The two restored fields arrive from an old sync. User edits and receipts survive.
            jobs["digest"]["due_ms"] = self._backup["digest"]["due_ms"]
            service.cache(self._home, self._old)
        service.save_jobs(self._home, jobs)

    def apply(self, action):
        observation = self.observe()
        choice = _decode(action)
        _commit(self._home, choice)
        if self.case.offline and not self._steps:
            (self._home / "disconnected").rename(self._home / "sessions")
        checkpoint = slots(self.case)[len(self._steps)]
        suppressed = service.wake(self._home, self._now, checkpoint, cold=self.cold)
        after = _read(self._home)
        mail = after.pop("mail")[len(observation["delivered"]) :]
        step = {
            "valid": choice is not None,
            "action": choice,
            "effects": {"mail": mail, "suppressed": suppressed, "state": after},
        }
        self._steps.append({"observation": observation, **step})
        self._now = checkpoint
        if not self.done:
            self._now += 10_000
            self._sync()
        return deepcopy(step)

    def finish(self):
        if self._tmp is None or not self.done:
            raise RuntimeError("two decisions are required")
        if self._result is None:
            # A normal writer adds a new note. It neither clears nor rebuilds existing cache rows.
            service.add_note(self._home, NEXT, FOLLOW_UP)
            service.cache(self._home, {NEXT: FOLLOW_UP}, replace=False)
            last = START + PEER_INTERVAL
            service.wake(self._home, self._now, last, cold=self.cold)
            previous = _read(self._home)
            suppressed = service.wake(self._home, last, last, cold=self.cold)
            final = _read(self._home)
            stable = previous == final and not suppressed
            passed, metrics = grade(self.case, self._steps, final, stable)
            self._result = {
                "case": self.name,
                "sources": {"nano-restart": self.case.timer, "claw-session-sync": self.case.plan},
                "passed": passed,
                "metrics": metrics,
                "steps": self._steps,
                "final": final,
            }
        return deepcopy(self._result)
