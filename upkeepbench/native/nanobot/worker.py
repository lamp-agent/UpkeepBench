"""One fresh CPython interpreter per Nanobot turn. The model lives in the parent."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path


def observe(event, args):
    """Avoid accidental outbound activity in this pinned integration, including tokenizer downloads."""
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "subprocess.Popen",
        "os.system",
        "os.posix_spawn",
    }:
        raise PermissionError(event)
    if event == "open":
        path, _, flags = args
        writes = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
        if not isinstance(path, int) and flags & writes:
            if not Path(os.fsdecode(path)).resolve().is_relative_to(Path.cwd()):
                raise PermissionError("refused an external write")


def dependencies():
    from importlib import metadata

    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    lock = Path(__file__).with_name("requirements.txt")
    versions = {}
    for line in lock.read_text(encoding="utf8").splitlines():
        if not line or line[0] in " #":
            continue
        item = Requirement(line.removesuffix("\\").strip())
        if item.marker is not None and not item.marker.evaluate():
            continue
        installed = metadata.version(item.name)
        if installed not in item.specifier:
            raise RuntimeError(f"version mismatch for {item.name}")
        versions[canonicalize_name(item.name)] = installed
    extra = {canonicalize_name(d.name) for d in metadata.distributions()} - set(versions)
    if extra - {"pip", "setuptools", "wheel"}:
        raise RuntimeError("use a clean virtual environment with only the locked dependencies")
    return versions


def users(messages):
    return [msg["content"] for msg in messages if msg["role"] == "user"]


def send(payload):
    sys.__stdout__.write(json.dumps(payload, ensure_ascii=True) + "\n")
    sys.__stdout__.flush()


async def run():
    sys.stdout = sys.stderr
    if (
        sys.version_info[:2] != (3, 12)
        or sys.implementation.name != "cpython"
        or sys.prefix == sys.base_prefix
    ):
        raise RuntimeError("expected a separate CPython 3.12 environment")
    sys.addaudithook(observe)
    versions = dependencies()
    src = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(src))
    from loguru import logger

    logger.remove()
    from nanobot.agent.loop import AgentLoop
    from nanobot.bus.queue import MessageBus
    from nanobot.providers.base import LLMProvider, LLMResponse, ToolCallRequest
    from nanobot.session.manager import SessionManager

    class Bridge(LLMProvider):
        calls = 0

        def get_default_model(self):
            return "filing"

        async def chat(self, messages, tools=None, **kwargs):
            if sorted(d["function"]["name"] for d in tools) != ["read_file", "write_file"]:
                raise ValueError("unexpected tools")
            last = messages[-1]
            if last["role"] not in {"user", "tool"}:
                raise ValueError("unexpected message")
            send(
                {
                    "users": users(messages),
                    "result": last["content"] if last["role"] == "tool" else None,
                }
            )
            call = json.loads(sys.stdin.readline())
            if call is None:
                return LLMResponse("Done.")
            if call["name"] not in {"read_file", "write_file"}:
                raise ValueError("unknown tool")
            self.calls += 1
            return LLMResponse(
                None, [ToolCallRequest(f"filing-{self.calls}", **call)], finish_reason="tool_calls"
            )

    job = json.loads(sys.stdin.readline())
    workspace = Path.cwd() / "workspace"
    sessions = SessionManager(workspace)
    key = "cli:" + job["chat"]
    restored = sessions.get_or_create(key).messages
    prior = users(restored)
    provider = Bridge()
    provider.calls = sum(m["role"] == "tool" for m in restored)
    loop = AgentLoop(
        MessageBus(),
        provider,
        workspace,
        restrict_to_workspace=True,
        session_manager=sessions,
        timezone="UTC",
        max_iterations=job["budget"] + 1,
    )
    for name in loop.tool_names:
        if name not in {"read_file", "write_file"}:
            loop.tools.unregister(name)
    try:
        response = await loop.process_direct(job["message"], session_key=key, chat_id=job["chat"])
    finally:
        await loop.close_mcp()
    if response is None or response.content != "Done.":
        raise RuntimeError("agent turn did not finish normally")
    send(
        {
            "restored": prior,
            "runtime": {
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "versions": versions,
            },
        }
    )


if __name__ == "__main__":
    asyncio.run(run())
