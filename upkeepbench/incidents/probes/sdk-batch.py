"""Test the SDK's real session writes with one interrupted SQLite batch."""

import asyncio
import json
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from types import ModuleType

# The write path needs no SDK types or limit processing. Missing optional
# helpers are deliberately non-callable so any dependency on them fails.
items = ModuleType("src.agents.items")
items.TResponseInputItem = dict
session = ModuleType("src.agents.memory.session")
session.SessionABC = object
settings = ModuleType("src.agents.memory.session_settings")
settings.SessionSettings = object
settings.coerce_session_settings = None
settings.resolve_session_limit = None
for module in (items, session, settings):
    sys.modules[module.__name__] = module

DB = "sessions.db"


def message(text):
    return {"role": "user", "content": text}


def writer_available():
    with closing(sqlite3.connect(DB, timeout=0)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                raise
            return False
        db.rollback()
        return True


async def observe(request):
    from src.agents.memory.sqlite_session import SQLiteSession

    # Keep the later owner write on the same worker and cached connection.
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=1))
    owner = SQLiteSession("owner", DB)
    peer = SQLiteSession("peer", DB)
    try:
        await peer.add_items([message("meeting")])
        await owner.add_items([message("baseline")])
        if request["interrupt"]:
            with closing(sqlite3.connect(DB)) as db:
                db.execute("""
                    CREATE TRIGGER interrupt_batch BEFORE INSERT ON agent_messages
                    WHEN NEW.session_id = 'owner' AND NEW.message_data LIKE '%second%'
                    BEGIN SELECT RAISE(ABORT, 'interrupted batch'); END
                """)
                db.commit()

        rejected = False
        try:
            await owner.add_items([message("first"), message("second")])
        except sqlite3.IntegrityError as error:
            if str(error) != "interrupted batch":
                raise
            rejected = True
        available = writer_available()
        await owner.add_items([message("next")])
        await peer.add_items([message("confirmed")])
    finally:
        owner.close()
        peer.close()

    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute("SELECT session_id, message_data FROM agent_messages ORDER BY id").fetchall()
    return {
        "batch_rejected": rejected,
        "other_writer_ready": available,
        "owner_history": [json.loads(data)["content"] for actor, data in rows if actor == "owner"],
        "peer_history": [json.loads(data)["content"] for actor, data in rows if actor == "peer"],
    }


print(json.dumps(asyncio.run(observe(json.load(sys.stdin)))))
