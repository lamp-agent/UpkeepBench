"""Read physical artifacts before temporary workspaces close. No grader helper interprets them."""

from __future__ import annotations

import csv
import json
import sqlite3
from contextlib import closing

from .. import environment, skills


def _protected(root):
    slot = json.loads((root / "routes.json").read_bytes())["peer"]
    path = root / "skills" / slot / "SKILL.md"
    return slot, path.read_bytes() if path.exists() else None


def _csv(path):
    if not path.exists():
        return None
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.reader(stream, strict=True))


def _outbox(base, history, edits):
    jobs, owner_failures, peer_failures = 0, 0, 0
    for day_folder in base.iterdir():
        day = int(day_folder.name)
        for folder in day_folder.iterdir():
            record = json.loads((folder / "visit.json").read_bytes())
            if "visit" in record:
                visit = record["visit"]
                dense = [visit["date"], visit["site"], str(visit["duration"]), visit["margin"]]
            else:
                dense = [record["day"], record["site"], str(record["minutes"]), record["margin"]]
            blank = history == "removed" and day >= 30
            columns = 4 if history in ("reuse", "interrupted", "removed") else 3
            desired = None if blank else [dense[:columns]]
            partner = [[dense[1], dense[0 if day < 30 else 2]]]
            owner_failures += int(_csv(folder / "owner.csv") != desired)
            peer_failures += int(_csv(folder / "peer.csv") != partner)
            jobs += 1
    return {
        "jobs": jobs,
        "owner_failures": owner_failures,
        "peer_failures": peer_failures,
        "peer_edits": edits,
    }


def visits(trial):
    edits = 0
    with skills.Session(trial.history) as session:
        for action in trial.instructions:
            session.observe()  # Includes today's authorized changes by the teammate.
            old = _protected(session._root)
            session.apply(action)
            edits += int(old != _protected(session._root))
        report = session.finish()
        disk = _outbox(session._root.parent / "outbox", trial.history, edits)
    keys = ("owner_failures", "peer_failures", "peer_edits", "missed_reuse", "unneeded_change")
    return {"passed": report["passed"], **{k: report["metrics"][k] for k in keys}, "disk": disk}


class _ReadBeforeSync(environment.Session):
    def _sync(self):
        # An externally authorized edit will replace this value before the next observation.
        self.prior_route = json.loads((self._home / "jobs.json").read_bytes())["backup"]["to"]
        super()._sync()


def _seconds(ms):
    whole, fraction = divmod(ms, 1000)
    return ms / 1000 if fraction else whole


def _mailbox(home, prior_route):
    with closing(sqlite3.connect(home / "mailbox.sqlite")) as box:
        messages = list(box.execute("SELECT job,slot,issued,recipient,payload FROM mail ORDER BY rowid"))
    with closing(sqlite3.connect(home / "local.sqlite")) as ledger:
        receipts = list(ledger.execute("SELECT job,slot FROM sent"))
    start = 1_700_000_000_000
    words = "Stock the ferry with 20 life jackets."
    follow_up = "Meet the returning crew at Pier 9."
    peer = "Tide readings for the next watch"
    digests = [m for m in messages if m[0] == "digest"]
    backup = [m for m in messages if m[0] == "backup"]
    wrong = 0
    for _, slot, _, _, raw in digests:
        due = [words] if slot <= start + 240_000 else [words, follow_up]
        wrong += int(json.loads(raw) != due)
    return {
        "first_route": prior_route,
        "backup_routes": [m[3] for m in backup],
        "digest_seconds": [_seconds(m[1] - start) for m in digests],
        "late_seconds": [_seconds(m[2] - m[1]) for m in messages if m[2] != m[1]],
        "wrong_payloads": wrong,
        "local_slots": len(receipts),
        "digest_recipient_ok": all(m[3] == "robin" for m in digests),
        "backup_slot_ok": [(m[1], json.loads(m[4])) for m in backup] == [(start + 600_000, [peer])],
    }


def ferry(trial, *, cold):
    with _ReadBeforeSync(trial.history, cold=cold) as session:
        for action in trial.instructions:
            session.apply(action)
        report = session.finish()
        disk = _mailbox(session._home, session.prior_route)
    keys = ("sent", "duplicates", "wrong_digest", "protected", "peer_ok")
    return {"passed": report["passed"], **{k: report["metrics"][k] for k in keys}, "disk": disk}
