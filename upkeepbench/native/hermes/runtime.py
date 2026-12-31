"""Run separate Hermes processes and independently reopen their SQLite and business state."""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path
from threading import Timer

from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from ..nanobot import contract
from . import assets, evidence


def _environment(home, work):
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR") if k in os.environ}
    for key in (
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "TMPDIR",
        "TEMP",
        "TMP",
        "HERMES_HOME",
    ):
        env[key] = str(home)
    env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32") if os.name == "nt" else os.defpath
    env["TERMINAL_CWD"] = str(work)
    return env


def _read_db(path):
    if not path.is_file() or path.is_symlink() or Path(str(path) + "-wal").exists():
        raise ValueError("expected a closed Hermes session database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        sessions = {}
        for key, model, source, count in db.execute(
            "SELECT id, model, source, message_count FROM sessions"
        ):
            if model != "filing" or source != "cli":
                raise ValueError("different Hermes session")
            sessions[key] = []
            if (
                count
                != db.execute("SELECT count(*) FROM messages WHERE session_id = ?", (key,)).fetchone()[0]
            ):
                raise ValueError("unexpected Hermes message count")
        for chat, role, content, key, calls, name in db.execute(
            "SELECT session_id, role, content, tool_call_id, tool_calls, tool_name "
            "FROM messages ORDER BY id"
        ):
            if chat not in sessions:
                raise ValueError("orphan Hermes session message")
            sessions[chat].append(
                evidence.normalize(role, content, key, parse(calls) if calls else None, name)
            )
    return sessions


def _disk(root, files, previous):
    path = root / "home" / "state.db"
    sessions = _read_db(path) if previous or path.exists() else {}
    if canonical(sessions) != canonical(evidence.sessions(previous)):
        raise ValueError("unexpected Hermes session transcript on disk")
    work = root / "workspace"
    actual = {}
    for item in work.rglob("*"):
        if item.is_symlink():
            raise ValueError("unexpected link in business state")
        if item.is_file():
            actual[item.relative_to(work).as_posix()] = item.read_bytes().decode("utf8")
    if actual != files:
        raise ValueError("different business files on disk")
    return {"sqlite": evidence.snapshot(sessions), "files_sha256": hash_value(actual)}


def _send(proc, obj):
    proc.stdin.write(canonical(obj).encode("ascii") + b"\n")
    proc.stdin.flush()


def _receive(proc):
    line = proc.stdout.readline(32768)
    if not line:
        raise RuntimeError("Hermes stopped before finishing")
    return parse(line)


def _exchange(proc, turn):
    _send(proc, {"chat": turn.chat, "message": turn.users[-1], "budget": contract.CALLS})
    receipts = []
    while not turn.stop:
        packet = _receive(proc)
        if packet["users"] != turn.users:
            raise ValueError("unexpected conversation in Hermes")
        if turn.steps:
            raw = parse(packet["result"])
            if canonical(raw) != canonical(evidence.effects(turn.steps)[0][-1]):
                raise ValueError("different native tool receipt")
            receipts.append(raw)
        elif packet["result"] is not None:
            raise ValueError("unexpected result at turn start")
        action = turn.respond()
        _send(proc, None if action is None else evidence.tool(turn.steps[-1]["choice"]))
    reply = _receive(proc)
    if proc.stdout.read(1) or proc.wait() != 0:
        raise RuntimeError("unexpected Hermes worker exit")
    restored = [evidence.normalize(*row) for row in reply["restored"]]
    if canonical(restored) != canonical(evidence.sessions(turn.previous).get(turn.chat, [])):
        raise ValueError("SessionDB returned different conversation history")
    assets.validate_runtime(reply["runtime"])
    return reply["runtime"], {
        "receipts": receipts,
        "operations": reply["operations"],
        "completions": reply["completions"],
        "restored_sha256": hash_value(restored),
    }


class Native:
    def __init__(self, python, archive=assets.ARCHIVE):
        self.python = Path(python).absolute()  # Keep a venv symlink intact.
        self.archive = Path(archive)
        self.runtime = None
        self.observations = {}

    def __enter__(self):
        if not self.python.is_file():
            raise ValueError("supply the isolated environment's Python executable")
        assets.SCRATCH.mkdir(exist_ok=True, parents=True)
        self.temp = tempfile.TemporaryDirectory(dir=assets.SCRATCH, prefix="run-")
        self.root = Path(self.temp.name).resolve()
        try:
            assets.stage(self.root, self.archive)
        except BaseException:
            self.temp.cleanup()
            raise
        return self

    def __exit__(self, *args):
        self.temp.cleanup()

    def _workspace(self, turn):
        scope, *branch = turn.tag.split("/")
        opening = self.root / scope
        if not branch:
            root = opening
            (root / "workspace").mkdir(parents=True)
            (root / "home").mkdir()
            # Avoid model metadata lookups. The completion provider is an in-process fixture.
            (root / "home" / "config.yaml").write_bytes(b"model:\n  context_length: 65536\n")
        else:
            side, stage = branch
            root = self.root / (scope + "-" + side)
            if stage == "resume":
                original = turn.previous[0][2]["files"]
                _disk(opening, original, turn.previous)
                shutil.copytree(opening, root)
                _disk(root, original, turn.previous)
        if not branch or branch[-1] == "resume":
            (root / "workspace" / contract.ROUTES).write_bytes(turn.before[contract.ROUTES].encode())
        _disk(root, turn.before, turn.previous)
        return root

    def __call__(self, turn):
        root = self._workspace(turn)
        work = root / "workspace"
        command = [
            str(self.python),
            "-I",
            "-B",
            "-X",
            "utf8",
            str(assets.ROOT / "worker.py"),
            str(self.root / "source"),
        ]
        with (
            tempfile.TemporaryFile(dir=self.root) as log,
            subprocess.Popen(
                command,
                cwd=work,
                env=_environment(root / "home", work),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log,
            ) as proc,
        ):
            timer = Timer(240, proc.kill)
            timer.start()
            try:
                runtime, observation = _exchange(proc, turn)
            except RuntimeError as exc:
                log.seek(0)
                message = log.read(16384).decode("utf8", errors="replace").strip()
                raise RuntimeError(f"{exc}. {message[-1200:]}") from exc
            finally:
                timer.cancel()
                if proc.poll() is None:
                    proc.kill()
        if self.runtime is not None and self.runtime != runtime:
            raise ValueError("Hermes runtime changed between turns")
        self.runtime = runtime
        previous = [*turn.previous, (turn.chat, turn.users[-1], turn.result())]
        observation.update(_disk(root, turn.files, previous))
        if canonical(observation) != canonical(evidence.expected(turn)):
            raise ValueError("Hermes file operations or session evidence changed")
        self.observations[turn.tag] = observation
