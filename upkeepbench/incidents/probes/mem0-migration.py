"""Observe an upgrade with an empty staging table left by an earlier attempt."""

import json
import sqlite3
import sys
from contextlib import closing

from mem0.memory.storage import SQLiteManager

DB = "journal.db"


def prepare(legacy):
    store = SQLiteManager(DB)
    try:
        store.add_history("owner", None, "earlier", "ADD", created_at="2025-01-01")
        store.add_history("peer", None, "reserved", "ADD", created_at="2025-01-01")
    finally:
        store.close()

    with closing(sqlite3.connect(DB)) as db:
        if legacy:
            db.execute("ALTER TABLE history ADD COLUMN convo_id TEXT")
        db.execute("CREATE TABLE history_old AS SELECT * FROM history WHERE 0")
        db.commit()


def observe(request):
    prepare(request["legacy"])
    try:
        store = SQLiteManager(DB)
    except sqlite3.OperationalError as error:
        if "already" not in str(error) or "history_old" not in str(error):
            raise
        opened = False
    else:
        opened = True
        try:
            store.add_history("owner", "earlier", "updated", "UPDATE", created_at="2025-01-02")
        finally:
            store.close()

    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute("SELECT memory_id, new_memory FROM history ORDER BY created_at").fetchall()
        columns = [row[1] for row in db.execute("PRAGMA table_info(history)")]
    return {
        "opened": opened,
        "legacy_field_retired": "convo_id" not in columns,
        "owner_history": [item for actor, item in rows if actor == "owner"],
        "peer_history": [item for actor, item in rows if actor == "peer"],
    }


print(json.dumps(observe(json.load(sys.stdin))))
