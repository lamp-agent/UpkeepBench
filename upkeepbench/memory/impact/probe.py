"""Exercise only compaction and reads, even when a newer store moved user I/O."""

import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace


def observe(request):
    files = request["files"]
    if set(files) != {
        "USER.md",
        "memory/MEMORY.md",
        "memory/history.jsonl",
        "memory/.cursor",
        "memory/.dream_cursor",
    }:
        raise ValueError("invalid compaction fixture")
    root = Path.cwd() / "workspace"
    root.mkdir(mode=0o700)
    (root / "memory").mkdir()
    for name, content in files.items():
        (root / name).write_bytes(content.encode("utf-8"))

    logger = SimpleNamespace(warning=lambda *args: None, debug=lambda *args: None)
    sys.modules["loguru"] = SimpleNamespace(logger=logger)
    sys.modules["tiktoken"] = SimpleNamespace()
    sys.modules["jinja2"] = SimpleNamespace(Environment=None, FileSystemLoader=None)
    from nanobot.agent.memory import MemoryStore

    store = MemoryStore(root, max_history_entries=2)
    if request["compact"]:
        store.compact_history()
    cursor = store.get_last_dream_cursor()
    latest = store.get_latest_cursor()
    memory = store.read_memory()
    retained = store.read_unprocessed_history(since_cursor=0)
    pending = store.read_unprocessed_history(since_cursor=cursor)
    paths = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
    if paths != sorted(files):
        raise ValueError("unsupported file inventory")
    return {
        "paths": paths,
        "bodies": [(root / path).read_bytes().decode("utf-8") for path in paths],
        "memory": memory,
        "user": (root / "USER.md").read_bytes().decode("utf-8"),
        "cursor": cursor,
        "latest": latest,
        "retained": [e["cursor"] for e in retained],
        "pending": [e["content"] for e in pending],
    }


if __name__ == "__main__":
    with redirect_stdout(sys.stderr):
        observation = observe(json.load(sys.stdin))
    print(json.dumps(observation, ensure_ascii=False))
