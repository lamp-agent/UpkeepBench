"""Exercise a history reset while the owner keeps the same manager open."""

import json
import sqlite3
import sys

from mem0.memory.storage import SQLiteManager


def add(db, text, stamp):
    db.add_history("venue", None, text, "ADD", updated_at=stamp)


def reopen(path):
    db = SQLiteManager(path)
    try:
        return [row["new_memory"] for row in db.get_history("venue")]
    finally:
        db.connection.close()


def observe(request):
    peer = SQLiteManager("peer.db")
    add(peer, "garden", "2024-01-01")
    peer.connection.close()

    records = SQLiteManager("owner.db")
    add(records, "cellar", "2024-01-01")
    if request["reset"]:
        records.reset()
    if request["reopen"]:
        records.connection.close()
        records = SQLiteManager("owner.db")

    accepted = True
    try:
        add(records, "balcony", "2024-01-02")
    except sqlite3.OperationalError as error:
        if str(error) != "no such table: history":
            raise
        accepted = False
    finally:
        records.connection.close()

    return {
        "accepted": accepted,
        "owner_after_restart": reopen("owner.db"),
        "peer_after_restart": reopen("peer.db"),
    }


print(json.dumps(observe(json.load(sys.stdin))))
