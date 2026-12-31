"""One SDK Runner turn. Only the parent process can supply a tool request."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

FOLDERS = ("Cedar", "Birch", "Maple", "Willow")
INVOICES = ("printer", "cable", "travel", "freight")
ROOT = Path(__file__).resolve().parent


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def send(value):
    sys.__stdout__.write(canonical(value) + "\n")
    sys.__stdout__.flush()


def guard(event, args):
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.sendto",
        "subprocess.Popen",
        "os.system",
        "os.posix_spawn",
    }:
        raise PermissionError(event)
    if event == "open":
        file, _, flags = args
        edits = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
        if not isinstance(file, int) and flags & edits:
            if not Path(os.fsdecode(file)).resolve().is_relative_to(Path.cwd()):
                raise PermissionError("refused an external write")


def versions():
    from importlib import metadata

    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    locked = {}
    for line in (ROOT / "requirements.txt").read_text(encoding="utf8").splitlines():
        if not line or line.startswith((" ", "#")):
            continue
        item = Requirement(line.removesuffix("\\").strip())
        if item.marker is None or item.marker.evaluate():
            actual = metadata.version(item.name)
            if actual not in item.specifier:
                raise RuntimeError("unlocked dependency " + item.name)
            locked[canonicalize_name(item.name)] = actual
    extra = {canonicalize_name(d.name) for d in metadata.distributions()} - set(locked)
    if extra - {"pip", "setuptools", "wheel"}:
        raise RuntimeError("use a dedicated virtual environment with only the locked wheels")
    return locked


def users(rows):
    return [m["content"] for m in rows if m.get("role") == "user"]


async def run():
    sys.stdout = sys.stderr
    if (
        sys.implementation.name != "cpython"
        or sys.version_info[:2] != (3, 12)
        or sys.prefix == sys.base_prefix
        or os.environ.get("OPENAI_AGENTS_DISABLE_TRACING") != "1"
    ):
        raise RuntimeError("run with an isolated CPython 3.12 environment and tracing disabled")
    sys.addaudithook(guard)
    installed = versions()

    from agents import (
        Agent,
        Model,
        ModelResponse,
        RunConfig,
        Runner,
        SQLiteSession,
        Usage,
        function_tool,
        set_tracing_disabled,
    )
    from openai.types.responses import (
        ResponseFunctionToolCall,
        ResponseOutputMessage,
        ResponseOutputText,
    )

    set_tracing_disabled(True)
    job = json.loads(sys.stdin.readline())
    workspace = Path.cwd() / "files"
    allowed = {
        f"{folder}/{invoice}.txt": invoice
        for invoice in INVOICES
        if invoice in job["invoices"]
        for folder in FOLDERS
    }

    @function_tool(failure_error_function=None)
    async def read_file(path: str, force: bool) -> str:
        """Read both saved filing routes from disk."""
        if path != "routes.json" or force is not True:
            raise ValueError("unknown read")
        return canonical({"defaults": json.loads((workspace / path).read_bytes())})

    @function_tool(failure_error_function=None)
    async def write_file(path: str, content: str) -> str:
        """Write one invoice or replace both saved routes."""
        if path == "routes.json":
            if content not in {
                canonical({"Quinn": a, "Jules": b}) for a in FOLDERS[:2] for b in FOLDERS[2:]
            }:
                raise ValueError("unexpected route")
        elif allowed.get(path) != content:
            raise ValueError("unknown invoice or folder")
        target = workspace / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode())
        return canonical({"written": path})

    class FilingModel(Model):
        def __init__(self, prior):
            self.number = 1 + len(users(prior))
            self.calls = sum(r.get("type") == "function_call" for r in prior)

        async def get_response(
            self,
            system_instructions,
            input,
            model_settings,
            tools,
            output_schema,
            handoffs,
            tracing,
            **kwargs,
        ):
            if (
                not tracing.is_disabled()
                or handoffs
                or output_schema is not None
                or sorted(t.name for t in tools) != ["read_file", "write_file"]
            ):
                raise ValueError("unexpected SDK configuration")
            last = input[-1]
            if last.get("role") == "user":
                output = None
            elif (
                last.get("type") == "function_call_output" and last["call_id"] == f"filing-{self.calls}"
            ):
                output = json.loads(last["output"])
            else:
                raise ValueError("unexpected tool history")
            send({"users": users(input), "result": output})
            request = json.loads(sys.stdin.readline())
            if request is None:
                event = ResponseOutputMessage(
                    id=f"done-{self.number}",
                    type="message",
                    role="assistant",
                    status="completed",
                    content=[ResponseOutputText(type="output_text", text="Done.", annotations=[])],
                )
            else:
                self.calls += 1
                event = ResponseFunctionToolCall(
                    type="function_call",
                    name=request["name"],
                    arguments=canonical(request["arguments"]),
                    call_id=f"filing-{self.calls}",
                )
            return ModelResponse(output=[event], usage=Usage(), response_id=None)

        def stream_response(self, *args, **kwargs):
            raise NotImplementedError("the filing task is non-streaming")

    session = SQLiteSession(job["chat"], Path.cwd() / "sessions.db")
    try:
        history = await session.get_items()
        agent = Agent(name="Filing", model=FilingModel(history), tools=[read_file, write_file])
        result = await Runner.run(
            agent,
            job["message"],
            session=session,
            max_turns=job["budget"] + 1,
            run_config=RunConfig(tracing_disabled=True),
        )
        if result.final_output != "Done.":
            raise RuntimeError("unexpected final answer")
    finally:
        session.close()
    send(
        {
            "restored": users(history),
            "runtime": {
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "versions": installed,
            },
        }
    )


if __name__ == "__main__":
    asyncio.run(run())
