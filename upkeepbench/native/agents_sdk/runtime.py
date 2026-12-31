"""Start an isolated SDK interpreter per turn and read its SQLite rows after it exits."""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path
from threading import Timer

from ...lab.guest import canonical, parse
from ..nanobot import contract
from . import validation


def environment(home):
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR") if k in os.environ}
    env.update(
        {
            k: str(home)
            for k in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TMP", "TEMP", "TMPDIR")
        }
    )
    env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32") if os.name == "nt" else os.defpath
    env["OPENAI_AGENTS_DISABLE_TRACING"] = "1"
    return env


def disk(work):
    actual = {}
    for path in work.rglob("*"):
        if path.is_symlink():
            raise ValueError("unexpected workspace link")
        if not path.is_file() or path == work / "sessions.db":
            continue
        if not path.is_relative_to(work / "files"):
            raise ValueError("unrecognized file or unclosed SQLite journal")
        actual[path.relative_to(work / "files").as_posix()] = path.read_bytes().decode("utf8")
    db = work / "sessions.db"
    sessions = {}
    if db.is_file():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
            if conn.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("session database failed its integrity check")
            for (chat,) in conn.execute("SELECT session_id FROM agent_sessions"):
                sessions[chat] = []
            for chat, content in conn.execute(
                "SELECT session_id, message_data FROM agent_messages ORDER BY id"
            ):
                if chat not in sessions:
                    raise ValueError("message without a session")
                sessions[chat].append(parse(content))
    return {"files": actual, "sessions": sessions}


def send(worker, value):
    worker.stdin.write(canonical(value).encode() + b"\n")
    worker.stdin.flush()


def receive(worker):
    line = worker.stdout.readline(32768)
    if not line.endswith(b"\n"):
        raise RuntimeError("SDK worker did not return a complete message")
    return parse(line)


def exchange(worker, turn):
    send(
        worker,
        {
            "chat": turn.chat,
            "invoices": list(turn.invoices),
            "message": turn.users[-1],
            "budget": contract.CALLS,
        },
    )
    while not turn.stop:
        observed = receive(worker)
        expected = {"users": turn.users, "result": turn.steps[-1]["result"] if turn.steps else None}
        if canonical(observed) != canonical(expected):
            raise ValueError(f"SDK history or file tool output differs in {turn.tag}")
        send(worker, turn.respond())
    end = receive(worker)
    if set(end) != {"restored", "runtime"} or end["restored"] != turn.users[:-1]:
        raise ValueError(f"SQLiteSession restored different user requests in {turn.tag}")
    if worker.stdout.read(1) or worker.wait() != 0:
        raise RuntimeError("unexpected SDK worker exit")
    validation.runtime(end["runtime"])
    return end["runtime"]


class Native:
    def __init__(self, python):
        self.python = Path(python).absolute()  # Resolving a venv symlink would skip the venv.
        self.runtime = None
        self.receipts = {}

    def __enter__(self):
        if not self.python.is_file():
            raise ValueError("supply the Python executable from the SDK virtual environment")
        self.tmp = tempfile.TemporaryDirectory(prefix="upkeep-sdk-")
        self.root = Path(self.tmp.name).resolve()
        return self

    def __exit__(self, *_):
        self.tmp.cleanup()

    def workspace(self, turn):
        scope, *branch = turn.tag.split("/")
        opening = self.root / scope
        if not branch:
            work = opening
            (work / "files").mkdir(parents=True)
        else:
            side, stage = branch
            work = self.root / f"{scope}-{side}"
            if stage == "resume":
                before = disk(opening)
                if canonical(before) != canonical(
                    {
                        "files": turn.previous[0][2]["files"],
                        "sessions": validation.expected(turn.previous),
                    }
                ):
                    raise ValueError("the opening changed before forking")
                shutil.copytree(opening, work)
                if disk(work) != before:
                    raise ValueError("fork changed earlier state")
        if not branch or branch[-1] == "resume":
            (work / "files" / contract.ROUTES).write_bytes(turn.before[contract.ROUTES].encode())
        target = {"files": turn.before, "sessions": validation.expected(turn.previous)}
        if canonical(disk(work)) != canonical(target):
            raise ValueError(f"wrong workspace for {turn.tag}")
        return work

    def __call__(self, turn):
        work = self.workspace(turn)
        cmd = [str(self.python), "-I", "-B", "-X", "utf8", str(validation.ROOT / "worker.py")]
        with (
            tempfile.TemporaryDirectory(dir=self.root) as home,
            subprocess.Popen(
                cmd, cwd=work, env=environment(home), stdin=subprocess.PIPE, stdout=subprocess.PIPE
            ) as worker,
        ):
            watchdog = Timer(120, worker.kill)
            watchdog.start()
            try:
                version = exchange(worker, turn)
            finally:
                watchdog.cancel()
                if worker.poll() is None:
                    worker.kill()
        if self.runtime is not None and self.runtime != version:
            raise ValueError("SDK interpreter changed between turns")
        self.runtime = version
        self.receipts[turn.tag] = validation.record(turn, disk(work))
