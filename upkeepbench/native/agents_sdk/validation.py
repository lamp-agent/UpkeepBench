"""Predict the SDK session log and check the exact worker version inventory offline."""

from __future__ import annotations

import re
from pathlib import Path

from ...lab.catalog import hash_value
from ...lab.guest import canonical
from ..nanobot import contract

ROOT = Path(__file__).resolve().parent
SDK = "0.30.0"


def dependencies(platform):
    if platform not in ("linux", "darwin", "win32"):
        raise ValueError("use CPython 3.12 on a desktop platform")
    required = {}
    for line in (ROOT / "requirements.txt").read_text(encoding="utf8").splitlines():
        if not line or line.startswith((" ", "#")):
            continue
        pinned, _, marker = line.removesuffix("\\").strip().partition(" ; ")
        if marker == "sys_platform == 'win32'" and platform != "win32":
            continue
        if marker == "sys_platform == 'emscripten'":
            continue
        if marker not in (
            "",
            "sys_platform != 'emscripten'",
            "sys_platform == 'win32'",
            "platform_python_implementation != 'PyPy'",
            "implementation_name != 'PyPy' and platform_python_implementation != 'PyPy'",
        ):
            raise ValueError("unrecognized dependency condition")
        name, version = pinned.split("==")
        required[name] = version
    if required.get("openai-agents") != SDK:
        raise ValueError("unexpected SDK pin")
    return required


def runtime(value):
    if (
        type(value) is not dict
        or set(value) != {"platform", "python", "versions"}
        or type(value["python"]) is not str
        or not re.fullmatch(r"3\.12\.\d+", value["python"])
        or value["versions"] != dependencies(value["platform"])
    ):
        raise ValueError("unexpected SDK runtime")


def expected(previous):
    """Represent exactly the items the SDK should have saved, grouped by conversation."""
    sessions = {}
    for chat, message, data in previous:
        items = sessions.setdefault(chat, [])
        number = 1 + sum(r.get("role") == "user" for r in items)
        calls = sum(r.get("type") == "function_call" for r in items)
        items.append({"role": "user", "content": message})
        for step in data["tools"]:
            calls += 1
            call_id = f"filing-{calls}"
            tool = contract.tool(step["choice"])
            items.extend(
                [
                    {
                        "name": tool["name"],
                        "arguments": canonical(tool["arguments"]),
                        "type": "function_call",
                        "call_id": call_id,
                    },
                    {
                        "call_id": call_id,
                        "type": "function_call_output",
                        "output": canonical(step["result"]),
                    },
                ]
            )
        items.append(
            {
                "id": f"done-{number}",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"text": "Done.", "type": "output_text", "annotations": []}],
            }
        )
    return sessions


def record(turn, disk=None):
    before = expected(turn.previous)
    history = expected(turn.previous + [(turn.chat, turn.users[-1], turn.result())])
    target = {"files": turn.files, "sessions": history}
    if disk is None:
        disk = target
    elif canonical(disk) != canonical(target):
        raise ValueError(f"SDK files or session items differ after {turn.tag}")
    sessions = disk["sessions"]
    return {
        "chat": turn.chat,
        "new_items": sessions[turn.chat][len(before.get(turn.chat, [])) :],
        "history_digests": {chat: hash_value(rows) for chat, rows in sessions.items()},
        "files": disk["files"],
    }
