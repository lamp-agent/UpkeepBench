"""Run the upstream agent in separate processes and independently inspect its disk state."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from threading import Timer

from ...lab.guest import canonical, parse
from . import assets, contract


def _environment(home, cache):
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR") if key in os.environ}
    for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TMPDIR", "TEMP", "TMP"):
        env[key] = str(home)
    env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32") if os.name == "nt" else os.defpath
    env["TIKTOKEN_CACHE_DIR"] = str(cache)
    return env


def _read_reply(raw, step):
    if not isinstance(raw, str):
        raise ValueError("missing native tool result")
    result = step["result"]
    if "defaults" in result:
        if raw.splitlines()[0] != "1| " + canonical(result["defaults"]):
            raise ValueError("different routes returned by read_file")
    else:
        content = contract.tool(step["choice"])["arguments"]["content"]
        prefix = f"Successfully wrote {len(content)} characters to "
        if not raw.startswith(prefix) or not raw.replace("\\", "/").endswith("/" + result["written"]):
            raise ValueError("unexpected write_file receipt")


def _session(rows, expected):
    index = 0
    for message, data in expected:
        if rows[index]["role"] != "user" or rows[index]["content"] != message:
            raise ValueError("unexpected user message on disk")
        index += 1
        for step in data["tools"]:
            assistant, response = rows[index], rows[index + 1]
            if assistant["role"] != "assistant" or len(assistant["tool_calls"]) != 1:
                raise ValueError("missing assistant tool request on disk")
            call = assistant["tool_calls"][0]
            name = call["function"]["name"]
            arguments = parse(call["function"]["arguments"])
            if canonical({"name": name, "arguments": arguments}) != canonical(
                contract.tool(step["choice"])
            ):
                raise ValueError("different native tool arguments on disk")
            if (
                response["role"] != "tool"
                or response["name"] != name
                or response["tool_call_id"] != call["id"]
            ):
                raise ValueError("tool response could not be attributed")
            _read_reply(response["content"], step)
            index += 2
        if rows[index]["role"] != "assistant" or rows[index]["content"] != "Done.":
            raise ValueError("unexpected final session message")
        index += 1
    if index != len(rows):
        raise ValueError("unaccounted session activity")


def _disk(workspace, files, previous):
    chats = {}
    for chat, message, data in previous:
        chats.setdefault("cli:" + chat, []).append((message, data))
    actual = {}
    for path in workspace.rglob("*"):
        if path.is_symlink():
            raise ValueError("untracked workspace link")
        if not path.is_file():
            continue
        if path.parent == workspace / "sessions" and path.suffix == ".jsonl":
            meta, *rows = [parse(line) for line in path.read_bytes().splitlines()]
            if meta.get("_type") != "metadata" or meta.get("key") not in chats:
                raise ValueError("unexpected session on disk")
            _session(rows, chats.pop(meta["key"]))
        else:
            actual[path.relative_to(workspace).as_posix()] = path.read_bytes().decode("utf8")
    if chats or files != actual:
        raise ValueError("different sessions or business files on disk")


def _send(proc, data):
    proc.stdin.write(canonical(data).encode("ascii") + b"\n")
    proc.stdin.flush()


def _exchange(proc, turn):
    _send(proc, {"chat": turn.chat, "message": turn.users[-1], "budget": contract.CALLS})
    while not turn.stop:
        line = proc.stdout.readline(32768)
        if not line:
            raise RuntimeError("native worker stopped before finishing the filing task")
        packet = parse(line)
        if packet["users"] != turn.users:
            raise ValueError("unexpected conversation reached the provider")
        if turn.steps:
            _read_reply(packet["result"], turn.steps[-1])
        elif packet["result"] is not None:
            raise ValueError("unexpected tool result at turn start")
        _send(proc, turn.respond())
    reply = parse(proc.stdout.readline(32768))
    if reply["restored"] != turn.users[:-1]:
        raise ValueError("SessionManager failed to load the expected preceding turn")
    if proc.stdout.read(1) or proc.wait() != 0:
        raise RuntimeError("unexpected native worker exit")
    assets.validate_runtime(reply["runtime"])
    return reply["runtime"]


class Native:
    """Context manager owning the source tree and all related synthetic workspaces."""

    def __init__(self, checkout, python, tokenizer):
        self.checkout = Path(checkout)
        # Preserve the virtual environment launcher on platforms with symlinked Python.
        self.python = Path(python).absolute()
        self.tokenizer = Path(tokenizer)
        self.runtime = None

    def __enter__(self):
        if not self.python.is_file():
            raise ValueError("supply the isolated environment's Python executable")
        assets.SCRATCH.mkdir(exist_ok=True, parents=True)
        self.temp = tempfile.TemporaryDirectory(dir=assets.SCRATCH, prefix="native-")
        self.root = Path(self.temp.name).resolve()
        try:
            assets.stage(self.root, self.checkout, self.tokenizer)
        except BaseException:
            self.temp.cleanup()
            raise
        return self

    def __exit__(self, *args):
        self.temp.cleanup()

    def _workspace(self, turn):
        scope, *branch = turn.tag.split("/")
        opening = self.root / scope / "workspace"
        if not branch:
            work = opening
            work.mkdir(parents=True)
            (work / contract.ROUTES).write_bytes(turn.before[contract.ROUTES].encode())
        else:
            side, stage = branch
            work = self.root / (scope + "-" + side) / "workspace"
            if stage == "resume":
                # Compare the opening bytes both before and after the fork, including its session.
                original = turn.previous[0][2]["files"]
                _disk(opening, original, turn.previous)
                shutil.copytree(opening, work)
                _disk(work, original, turn.previous)
                (work / contract.ROUTES).write_bytes(turn.before[contract.ROUTES].encode())
        _disk(work, turn.before, turn.previous)
        return work

    def __call__(self, turn):
        work = self._workspace(turn)
        command = [
            str(self.python),
            "-I",
            "-B",
            "-X",
            "utf8",
            str(assets.ROOT / "worker.py"),
            str(self.root / "source"),
        ]
        with subprocess.Popen(
            command,
            cwd=work.parent,
            env=_environment(work.parent, self.root / "tokenizer"),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as proc:
            timer = Timer(1500, proc.kill)
            timer.start()
            try:
                runtime = _exchange(proc, turn)
            finally:
                timer.cancel()
                if proc.poll() is None:
                    proc.kill()
        if self.runtime is not None and self.runtime != runtime:
            raise ValueError("native runtime changed between invocations")
        self.runtime = runtime
        _disk(work, turn.files, turn.previous + [(turn.chat, turn.users[-1], turn.result())])
