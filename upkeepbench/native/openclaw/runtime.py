"""Launch one restricted OpenClaw source worker for each new user message."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Timer

from ...incidents import sources
from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from ..nanobot import contract

ROOT = Path(__file__).resolve().parent
DEFAULT = Path("runs/v15-openclaw")
LOCK = "bc7099a1815420f0198cc62b46238bbee9b7f9d862c4701748590217b2c4e4c0"


def acquire(root=DEFAULT, *, download=False):
    spec = parse((ROOT / "sources.json").read_bytes())
    if hash_value(spec) != LOCK:
        raise ValueError("changed OpenClaw source manifest")
    files = {}
    for name, entry in spec["files"].items():
        url = f"https://raw.githubusercontent.com/openclaw/openclaw/{spec['commit']}/{name}"
        expected = {k: entry[k] for k in ("sha256", "bytes")}
        data = sources.cached(url, root / "cache", expected, name, download=download)
        files[name] = data.decode("utf8")
    return files


def tool(action):
    """Use the same business actions with OpenClaw names and arguments."""
    obj = contract.tool(action)
    if obj["name"] == "read_file":
        return {"name": "read", "arguments": {"path": contract.ROUTES}}
    return {"name": "write", "arguments": obj["arguments"]}


def _roles(data):
    return ["user"] + ["assistant", "toolResult"] * len(data["tools"]) + ["assistant"]


def evidence(turn):
    events = ["agent_start"]
    repeated, unchanged = [], []
    previous, streak = None, 0
    files = dict(turn.before)
    for index, step in enumerate(turn.steps, 1):
        request = tool(step["choice"])
        name, args = request["name"], request["arguments"]
        events += ["tool_execution_start/" + name, "tool_execution_end/" + name]
        streak = streak + 1 if previous == request else 1
        if streak == 3:
            repeated.append(index)
        previous = request
        if name == "write":
            if files.get(args["path"]) == args["content"]:
                unchanged.append(index)
            files[args["path"]] = args["content"]
    return {
        "events": [*events, "agent_end"],
        "repeated": repeated,
        "unchanged": unchanged,
        "restored": [role for c, _, row in turn.previous if c == turn.chat for role in _roles(row)],
        "appended": _roles(turn.result()),
        "requests": [call["request"] for call in turn.calls],
        "tools_digest": hash_value(turn.steps),
        "files_digest": hash_value(turn.files),
    }


def _session(path, expected):
    entries = [parse(line) for line in path.read_bytes().splitlines()]
    parent, messages = None, []
    for index, entry in enumerate(entries):
        if (
            entry["type"] != "message"
            or entry["parentId"] != parent
            or entry["id"] != f"entry-{index}"
        ):
            raise ValueError("broken transcript chain")
        messages.append(entry["message"])
        parent = entry["id"]
    if [m["role"] for m in messages] != [role for _, row in expected for role in _roles(row)]:
        raise ValueError("missing or unexpected transcript messages")
    it = iter(messages)
    for text, row in expected:
        if next(it)["content"] != text:
            raise ValueError("different user message")
        for step in row["tools"]:
            (call,) = next(it)["content"]
            result = next(it)
            request = tool(step["choice"])
            if (
                call["type"] != "toolCall"
                or request != {"name": call["name"], "arguments": call["arguments"]}
                or result["toolCallId"] != call["id"]
                or result["toolName"] != call["name"]
                or result.get("isError")
            ):
                raise ValueError("unexpected tool execution on disk")
            args = request["arguments"]
            if request["name"] == "read":
                receipt = canonical(step["result"]["defaults"])
            elif result["details"]["changed"] is False:
                receipt = (
                    f"No changes made to {args['path']}. The file already has identical content."
                )
            else:
                receipt = (
                    f"Successfully wrote {len(args['content'].encode())} bytes to {args['path']}"
                )
            # The worker checks the exact optional third-repeat note with the pinned formatter.
            if result["content"][0] != {"type": "text", "text": receipt}:
                raise ValueError("tool receipt differs from session")
        if next(it)["stopReason"] != "stop":
            raise ValueError("unfinished session")


def _disk(work, files, sessions):
    chats, actual = {}, {}
    for chat, text, row in sessions:
        chats.setdefault(chat, []).append((text, row))
    for path in work.rglob("*"):
        if path.is_symlink():
            raise ValueError("unexpected workspace link")
        if not path.is_file():
            continue
        if path.parent == work / "sessions" and path.suffix == ".jsonl" and path.stem in chats:
            _session(path, chats.pop(path.stem))
        elif path.is_relative_to(work / "files"):
            actual[path.relative_to(work / "files").as_posix()] = path.read_bytes().decode("utf8")
        else:
            raise ValueError("unexpected workspace file")
    if chats or actual != files:
        raise ValueError("missing session or different business files")
    return actual


def _send(process, value):
    # The invoice keys define the provider schema's enum order.
    line = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    process.stdin.write(line.encode("ascii") + b"\n")
    process.stdin.flush()


def _receive(process):
    line = process.stdout.readline(32768)
    if not line:
        raise RuntimeError(
            "OpenClaw worker stopped: " + process.stderr.read(1200).decode("utf8", "replace")
        )
    return parse(line)


def _exchange(process, turn, files):
    _send(
        process,
        {"sources": files, "chat": turn.chat, "user": turn.users[-1], "invoices": turn.invoices},
    )
    stamps = []
    while not turn.stop:
        view = _receive(process)
        expected = {
            "conversation": turn.users,
            "invoices": turn.invoices,
            "steps": turn.steps,
            "remaining": contract.CALLS - len(turn.calls),
        }
        if canonical(view) != canonical(expected):
            raise ValueError("OpenClaw context or actual tool receipts diverged")
        stamp = hash_value(contract.request(view))
        saved = None
        if view["remaining"]:
            stamps.append(stamp)
        if turn.tape is not None and view["remaining"]:
            saved = turn.tape[turn.tag]["calls"][len(turn.calls)]
            if stamp != saved["request"]:
                raise ValueError("different request before replay")
        action = turn.respond()
        if view["remaining"] and stamp != turn.calls[-1]["request"]:
            raise ValueError("different request reached filing provider")
        if saved is not None and canonical(saved) != canonical(turn.calls[-1]):
            raise ValueError("changed recorded decision")
        choice = contract.decode(saved["record"], turn.invoices) if saved else None
        if action and saved is None:
            choice = turn.steps[-1]["choice"]
        _send(process, tool(choice) if action else None)
    result = _receive(process)
    if process.stdout.read(1) or process.wait():
        raise RuntimeError("unexpected OpenClaw worker exit")
    version = result.pop("runtime")
    validate_runtime(version)
    result.update(requests=stamps, tools_digest=hash_value(view["steps"]))
    return version, result


def validate_runtime(version):
    if (
        not isinstance(version, dict)
        or set(version) != {"node", "platform"}
        or version["platform"] not in ("darwin", "linux", "win32")
        or not isinstance(version["node"], str)
        or not re.fullmatch(r"v26\.\d+\.\d+", version["node"])
    ):
        raise ValueError("unexpected OpenClaw worker runtime")


class Native:
    """Keep one branch per directory, a private home and no ambient Node configuration."""

    def __init__(self, root=DEFAULT):
        self.node = shutil.which("node")
        if not self.node:
            raise RuntimeError("Node 26 is required")
        self.sources = acquire(root)
        self.driver = "\n".join(
            (ROOT / name).read_text("utf8") for name in ("loader.mjs", "worker.mjs")
        )
        self.temp = TemporaryDirectory(dir=root.resolve(), prefix="panel-")
        self.root = Path(self.temp.name)
        self.runtime = None
        self.observed = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.temp.cleanup()

    def __call__(self, turn):
        suffix = turn.tag.split("/")
        base = self.root / suffix[0]
        if len(suffix) == 1:
            work = base
            (work / "files").mkdir(parents=True)
            (work / "sessions").mkdir()
            (work / "home").mkdir()
        else:
            work = self.root / "-".join(suffix[:2])
            if suffix[-1] == "resume":
                shutil.copytree(base, work)
                _disk(work, turn.previous[0][2]["files"], turn.previous)
        if suffix[-1] != "fresh":
            (work / "files" / contract.ROUTES).write_bytes(turn.before[contract.ROUTES].encode())
        _disk(work, turn.before, turn.previous)
        home = str(work / "home")
        env = {k: v for k, v in os.environ.items() if k.upper() in {"WINDIR", "SYSTEMROOT"}}
        env.update(
            HOME=home,
            USERPROFILE=home,
            TEMP=home,
            TMP=home,
            OPENCLAW_HOME=home,
            OPENCLAW_STATE_DIR=home,
            OPENCLAW_CONFIG_PATH=str(work / "home" / "config.json"),
        )
        args = [
            self.node,
            "--permission",
            f"--allow-fs-read={work}",
            f"--allow-fs-write={work}",
            "--no-warnings",
            "--max-old-space-size=96",
            "--input-type=module",
            "--eval",
            self.driver,
        ]
        with subprocess.Popen(
            args,
            cwd=work,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as proc:
            timer = Timer(30, proc.kill)
            timer.start()
            try:
                version, observed = _exchange(proc, turn, self.sources)
            finally:
                timer.cancel()
                if proc.poll() is None:
                    proc.kill()
        if self.runtime and version != self.runtime:
            raise ValueError("Node version changed across restarts")
        self.runtime = version
        sessions = [*turn.previous, (turn.chat, turn.users[-1], turn.result())]
        observed["files_digest"] = hash_value(_disk(work, turn.files, sessions))
        if canonical(observed) != canonical(evidence(turn)):
            raise ValueError("unexpected OpenClaw session or loop events")
        self.observed[turn.tag] = observed
