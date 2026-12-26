"""Reopen two memory files after a single edit or an atomic batch."""

import json
import os
import sys
from pathlib import Path
from types import ModuleType


def observe(params):
    os.environ["HERMES_HOME"] = str(Path.cwd() / "profile")
    sys.modules["yaml"] = ModuleType("yaml")
    sys.modules["yaml"].SafeDumper = object
    sys.modules["yaml"].SafeLoader = object
    from tools.memory_tool import MemoryStore

    store = MemoryStore()
    store.load_from_disk()
    for target, note in (
        ("memory", "Use blue labels for archived drafts"),
        ("memory", "Use blue labels"),
        ("user", "Prefers short summaries"),
    ):
        added = store.add(target, note)
        if not added["success"]:
            raise RuntimeError(added["error"])

    if params["batch"]:
        result = store.apply_batch(
            "memory",
            [
                {"action": "add", "content": "Keep weekly copies"},
                {"action": "remove", "old_text": params["query"]},
            ],
        )
    else:
        result = store.replace("memory", params["query"], "Use green labels")
    if not result["success"] and "multiple" not in result["error"].lower():
        raise RuntimeError(result["error"])

    reopened = MemoryStore()
    reopened.load_from_disk()
    return {
        "success": result["success"],
        "entries": reopened.memory_entries,
        "profile": reopened.user_entries,
    }


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin))))
