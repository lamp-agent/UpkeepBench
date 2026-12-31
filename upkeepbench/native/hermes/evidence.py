"""Independent expectations for Hermes tool replies, terminal operations and SQLite rows."""

from __future__ import annotations

import json

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from ..nanobot import contract

ROUTES = contract.ROUTES


def tool(choice):
    call = contract.tool(choice)
    # Only Nanobot has a force flag. Hermes reports duplicate reads explicitly.
    call["arguments"].pop("force", None)
    return call


def effects(steps):
    receipts, operations = [], []
    cached = None
    for step in steps:
        args = tool(step["choice"])["arguments"]
        path = args["path"]
        if "defaults" in step["result"]:
            body = canonical(step["result"]["defaults"])
            if cached is not None:
                if cached != body:
                    raise ValueError("unexplained change between reads")
                reply = {
                    "status": "unchanged",
                    "message": (
                        "File unchanged since last read. The content from the earlier "
                        "read_file result in this conversation is still current — refer "
                        "to that instead of re-reading."
                    ),
                    "path": path,
                    "dedup": True,
                    "content_returned": False,
                }
            else:
                cached = body
                reply = {
                    "content": f"     1|{body}",
                    "total_lines": 0,  # wc -l counts delimiters. The one-line JSON has none.
                    "file_size": len(body.encode()),
                    "truncated": False,
                    "is_binary": False,
                    "is_image": False,
                }
                operations.extend([[name, path] for name in ("size", "head", "read", "lines")])
        else:
            if path == ROUTES:
                cached = None
            else:
                operations.append(["mkdir", path.split("/")[0]])
            operations.extend([["write", path], ["size", path]])
            reply = {"bytes_written": len(args["content"].encode()), "dirs_created": path != ROUTES}
        receipts.append(reply)
    return receipts, operations


def sessions(previous):
    """Columns are role, content, tool_call_id, tool_calls, tool_name."""
    chats = {}
    for chat, message, data in previous:
        rows = chats.setdefault(chat, [])
        number = sum(row[0] == "tool" for row in rows)
        rows.append(["user", message, None, None, None])
        receipts, _ = effects(data["tools"])
        for step, receipt in zip(data["tools"], receipts):
            number += 1
            key = f"filing-{number}"
            request = tool(step["choice"])
            request["arguments"] = json.dumps(request["arguments"], sort_keys=True)
            call = {
                "type": "function",
                "id": key,
                "call_id": key,
                "response_item_id": f"fc_{key}",
                "function": request,
            }
            rows.append(["assistant", "", None, [call], None])
            rows.append(["tool", receipt, key, None, None])
        rows.append(["assistant", "Done.", None, None, None])
    return chats


def normalize(role, content, key, calls, name):
    if role == "tool":
        content = parse(content)
    return [role, content, key, calls, name]


def snapshot(chats):
    return {name: {"messages": len(rows), "sha256": hash_value(rows)} for name, rows in chats.items()}


def expected(turn):
    data = turn.result()
    receipts, operations = effects(turn.steps)
    prior = sessions(turn.previous)
    current = sessions([*turn.previous, (turn.chat, turn.users[-1], data)])
    return {
        "completions": len(turn.steps) + 1,
        "operations": operations,
        "receipts": receipts,
        "restored_sha256": hash_value(prior.get(turn.chat, [])),
        "sqlite": snapshot(current),
        "files_sha256": hash_value(data["files"]),
    }
