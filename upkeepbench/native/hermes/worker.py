"""One offline turn through the pinned Hermes AIAgent, file tools and SessionDB."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

TOOLS = {"read_file", "write_file"}
MODEL = "filing"


class FilingEnvironment:
    """Hermes terminal backend for six fixed operations, with no shell interpreter."""

    def __init__(self):
        self.cwd = str(Path.cwd())
        self.operations = []

    def execute(self, command, *, cwd, stdin_data=None):
        if cwd != self.cwd:
            raise ValueError("unexpected file tool directory")
        commands = {
            "wc -c < '{path}' 2>/dev/null": "size",
            "head -c 1000 '{path}' 2>/dev/null": "head",
            "sed -n '1,500p' '{path}'": "read",
            "wc -l < '{path}'": "lines",
            "mkdir -p '{path}'": "mkdir",
            "cat > '{path}'": "write",
        }
        folders = ("Cedar", "Birch", "Maple", "Willow")
        names = ("printer", "cable", "travel", "freight")
        files = ["routes.json", *(f"{folder}/{name}.txt" for folder in folders for name in names)]
        for template, op in commands.items():
            for path in folders if op == "mkdir" else files:
                if command == template.format(path=path):
                    return self._apply(op, Path(path), stdin_data)
        raise ValueError("unexpected Hermes terminal operation")

    def _apply(self, op, path, content):
        self.operations.append([op, path.as_posix()])
        if op == "write":
            path.write_bytes(content.encode("utf8"))
            return {"output": ""}
        if content is not None:
            raise ValueError("unexpected input to file tool")
        if op == "mkdir":
            path.mkdir(exist_ok=True)
            return {"output": ""}
        data = path.read_bytes()
        if op == "size":
            return {"output": str(len(data))}
        if op == "lines":
            return {"output": str(data.count(b"\n"))}
        if op == "head":
            data = data[:1000]
        if op == "read" and data.count(b"\n") >= 500:
            raise ValueError("out-of-panel file length")
        return {"output": data.decode("utf8")}

    def cleanup(self):
        pass


def restrict(src, home):
    """Catch accidental external activity in the pinned Python code."""
    writable = (home, Path.cwd())
    readable = (*writable, src, Path(sys.prefix), Path(sys.base_prefix), Path(__file__).parent)

    def observe(event, args):
        if event in {
            "socket.connect",
            "socket.getaddrinfo",
            "socket.sendto",
            "socket.bind",
            "subprocess.Popen",
            "os.system",
            "os.posix_spawn",
            "os.exec",
            "os.spawn",
        }:
            raise PermissionError(event)
        if event == "open":
            path, _, flags = args
            if isinstance(path, int) or os.fsdecode(path) == os.devnull:
                return
            writes = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
            roots = writable if flags & writes else readable
            target = Path(os.fsdecode(path)).resolve()
            if not any(target.is_relative_to(root) for root in roots):
                raise PermissionError("outside synthetic run")

    sys.addaudithook(observe)


def dependencies():
    from importlib import metadata

    from packaging.utils import canonicalize_name

    lock = Path(__file__).with_name("requirements.txt")
    versions = {}
    for line in lock.read_text(encoding="utf8").splitlines():
        if not line or line[0] in " #":
            continue
        name, version = line.split()[0].split("==")
        if metadata.version(name) != version:
            raise RuntimeError(f"version mismatch for {name}")
        versions[name] = version
    extra = {canonicalize_name(d.name) for d in metadata.distributions()} - set(versions)
    if extra - {"pip", "setuptools", "wheel"}:
        raise RuntimeError("use a clean virtual environment with only the locked dependencies")
    return versions


def send(payload):
    sys.__stdout__.write(json.dumps(payload, ensure_ascii=True) + "\n")
    sys.__stdout__.flush()


def users(messages):
    return [m["content"] for m in messages if m["role"] == "user"]


def run():
    sys.stdout = sys.stderr
    if (
        sys.version_info[:2] != (3, 12)
        or sys.implementation.name != "cpython"
        or sys.prefix == sys.base_prefix
    ):
        raise RuntimeError("expected a separate CPython 3.12 environment")
    src = Path(sys.argv[1]).resolve()
    home = Path(os.environ["HERMES_HOME"]).resolve()
    restrict(src, home)
    versions = dependencies()
    sys.path.insert(0, str(src))
    from hermes_state import SessionDB
    from openai.types.chat import ChatCompletion
    from run_agent import AIAgent
    from tools.terminal_tool import _active_environments

    class FilingAgent(AIAgent):
        def _interruptible_api_call(self, api_kwargs):
            if {t["function"]["name"] for t in api_kwargs["tools"]} != TOOLS:
                raise ValueError("unexpected Hermes tool definitions")
            messages = api_kwargs["messages"]
            last = messages[-1]
            if last["role"] not in {"user", "tool"}:
                raise ValueError("unexpected Hermes completion input")
            send(
                {
                    "users": users(messages),
                    "result": last["content"] if last["role"] == "tool" else None,
                }
            )
            call = json.loads(sys.stdin.readline())
            message = {"role": "assistant", "content": "Done."}
            if call is not None:
                if call["name"] not in TOOLS:
                    raise ValueError("unknown file tool")
                self.calls += 1
                message = {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "type": "function",
                            "id": f"filing-{self.calls}",
                            "function": {
                                "name": call["name"],
                                "arguments": json.dumps(call["arguments"], sort_keys=True),
                            },
                        }
                    ],
                }
            return ChatCompletion(
                id="filing",
                created=1,
                model=MODEL,
                object="chat.completion",
                choices=[
                    {
                        "index": 0,
                        "message": message,
                        "finish_reason": "tool_calls" if call is not None else "stop",
                    }
                ],
            )

    job = json.loads(sys.stdin.readline())
    env = FilingEnvironment()
    _active_environments["default"] = env
    key = job["chat"]
    db = SessionDB(home / "state.db")
    try:
        history = db.get_messages_as_conversation(key)
        restored = [
            [m["role"], m["content"], m.get("tool_call_id"), m.get("tool_calls"), m.get("tool_name")]
            for m in history
        ]
        agent = FilingAgent(
            model=MODEL,
            provider="custom",
            api_mode="chat_completions",
            base_url="http://127.0.0.1:1/v1",
            api_key="unused",
            session_db=db,
            session_id=key,
            platform="cli",
            quiet_mode=True,
            enabled_toolsets=["file"],
            tool_delay=0,
            # Five file decisions may require a sixth, non-decision closing message.
            # Hermes marks a turn incomplete when it uses exactly max_iterations.
            # The parent still ends provider decisions at the shared budget.
            max_iterations=job["budget"] + 2,
            skip_context_files=True,
            skip_memory=True,
            checkpoints_enabled=False,
        )
        agent._disable_streaming = True
        agent.tools = [t for t in agent.tools if t["function"]["name"] in TOOLS]
        agent.valid_tool_names = {t["function"]["name"] for t in agent.tools}
        agent.calls = sum(m["role"] == "tool" for m in history)
        result = agent.run_conversation(job["message"], conversation_history=history, task_id="default")
    finally:
        db.close()
    if not result["completed"] or result["interrupted"] or result["final_response"] != "Done.":
        raise RuntimeError("Hermes did not finish the turn")
    send(
        {
            "restored": restored,
            "completions": result["api_calls"],
            "operations": env.operations,
            "runtime": {
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "versions": versions,
            },
        }
    )


if __name__ == "__main__":
    run()
