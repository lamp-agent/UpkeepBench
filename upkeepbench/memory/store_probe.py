"""Run a MemoryStore transaction inside a disposable incident worker.

Only the wall clock used by the memory module is fixed. MemoryStore formats
new timestamps and allocates its own cursors. Restored files retain their bytes.
"""

import json
import sys
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# Legacy HISTORY.md triggers a migration on open. Restrict snapshots to the
# current files so opening an existing workspace can serve as a read-only step.
_FILES = frozenset(
    {
        "SOUL.md",
        "USER.md",
        "memory/MEMORY.md",
        "memory/history.jsonl",
        "memory/.cursor",
        "memory/.dream_cursor",
    }
)


def _restore(root, files):
    if not isinstance(files, dict) or not _FILES.issuperset(files):
        raise ValueError("Unsupported memory workspace path")
    if not all(isinstance(body, str) for body in files.values()):
        raise ValueError("Workspace files must contain UTF-8 text")

    # Exclusive creation also rejects a preexisting workspace symlink.
    root.mkdir(mode=0o700)
    for name, body in files.items():
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(body.encode("utf-8"))


def _apply(store, op):
    if not isinstance(op, dict) or len(op) != 1:
        raise ValueError("Expected one memory operation")
    match op:
        case {"write_memory": str(text)}:
            store.write_memory(text)
        case {"write_user": str(text)}:
            store.write_user(text)
        case {"append": str(text)}:
            store.append_history(text)
        case {"cursor": int(cursor)} if type(cursor) is int:
            store.set_last_dream_cursor(cursor)
        case {"compact": True}:
            store.compact_history()
        case _:
            raise ValueError("Invalid memory operation or argument")


def _snapshot(root, store):
    cursor = store.get_last_dream_cursor()
    retained = store.read_unprocessed_history(since_cursor=0)
    pending = store.read_unprocessed_history(since_cursor=cursor)
    paths, bodies = [], []
    for name in sorted(_FILES):
        path = root / name
        if path.is_file():
            paths.append(name)
            bodies.append(path.read_bytes().decode("utf-8"))
    return {
        "paths": paths,
        "bodies": bodies,
        "memory": store.read_memory(),
        "user": store.read_user(),
        "cursor": cursor,
        "latest": store.get_latest_cursor(),
        "retained": [row["cursor"] for row in retained],
        "pending": [row["content"] for row in pending],
    }


def observe(data):
    limit = data["limit"]
    ops = data.get("ops", [])
    if type(limit) is not int or not isinstance(ops, list):
        raise ValueError("Expected an integer history limit and a list of operations")

    root = Path.cwd() / "workspace"
    _restore(root, data["files"])

    # The same import-only dependencies as the frozen nano-memory probe.
    logger = SimpleNamespace(warning=lambda *args: None, debug=lambda *args: None)
    sys.modules["loguru"] = SimpleNamespace(logger=logger)
    sys.modules["tiktoken"] = SimpleNamespace()
    sys.modules["jinja2"] = SimpleNamespace(Environment=None, FileSystemLoader=None)

    from nanobot.agent import memory

    with patch.object(memory, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 1, 1, tzinfo=UTC)
        store = memory.MemoryStore(root, max_history_entries=limit)
        for operation in ops:
            _apply(store, operation)
        reopened = memory.MemoryStore(root, max_history_entries=limit)
        return _snapshot(root, reopened)


if __name__ == "__main__":
    with redirect_stdout(sys.stderr):
        result = observe(json.load(sys.stdin))
    payload = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(payload) > 16384:
        raise ValueError("Memory observation exceeds 16 KiB")
    sys.stdout.buffer.write(payload + b"\n")
