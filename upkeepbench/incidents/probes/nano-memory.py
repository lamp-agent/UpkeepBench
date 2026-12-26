"""Compact a real memory workspace and consume the pending history after reopening."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace


def observe(data):
    sys.modules["loguru"] = SimpleNamespace(logger=SimpleNamespace(warning=lambda *args: None))
    sys.modules["tiktoken"] = SimpleNamespace()
    sys.modules["jinja2"] = SimpleNamespace(Environment=None, FileSystemLoader=None)

    from nanobot.agent.memory import MemoryStore

    store = MemoryStore(Path.cwd(), max_history_entries=data["limit"])
    store.write_memory(data["memory"])
    for event in data["events"]:
        store.append_history(event)
    store.set_last_dream_cursor(data["processed"])
    store.compact_history()

    restored = MemoryStore(Path.cwd(), max_history_entries=data["limit"])
    cursor = restored.get_last_dream_cursor()
    retained = restored.read_unprocessed_history(since_cursor=0)
    pending = restored.read_unprocessed_history(since_cursor=cursor)
    return {
        "retained": [event["cursor"] for event in retained],
        "pending": [event["content"] for event in pending],
        "processed": cursor,
        "memory": restored.read_memory(),
        "next_cursor": restored.append_history("Follow up"),
    }


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin))))
