"""One trusted agent per run, one public observation per line, no shell or command strings."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

from ..lab.guest import parse

MAX_REPLY = 64 * 1024
DEFAULT_TIMEOUT = 60


class AgentError(RuntimeError):
    """The transport could not obtain a valid protocol message."""


def _encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")


def _decode(data, number):
    try:
        if len(data) > MAX_REPLY:
            raise AgentError(f"reply {number} exceeds {MAX_REPLY} bytes")
        action = parse(data.decode("utf8"))
        if not isinstance(action, dict):
            raise ValueError("expected an object")
        # Reject non-finite floats, including overflow from values such as 1e999,
        # and unpaired surrogates, even when the JSON parser accepted their spelling.
        _encode(action)
    except (TypeError, ValueError, RecursionError, OverflowError) as exc:
        raise AgentError(f"reply {number} must be a UTF-8 JSON object with unique keys") from exc
    return action


def callback(agent):
    """Use the same JSON boundary for callables as external clients. Discard mutations."""
    count = 0

    def decide(packet):
        nonlocal count
        count += 1
        action = agent(parse(_encode(packet)))
        try:
            raw = _encode(action)
        except (TypeError, ValueError, RecursionError, OverflowError) as exc:
            raise AgentError(f"action {count} cannot be represented in JSON") from exc
        return _decode(raw, count)

    return decide


def python_client(path):
    source = Path(path).resolve(strict=True)
    if not source.is_file():
        raise ValueError("expected a trusted Python client file")
    return [sys.executable, "-I", "-B", "-u", "-X", "utf8", str(source)]


def _arguments(argv):
    if not isinstance(argv, (list, tuple)) or not argv:
        raise ValueError("command must be a nonempty argument list")
    args = [os.fspath(a) if isinstance(a, os.PathLike) else a for a in argv]
    if not all(isinstance(s, str) and "\0" not in s for s in args) or not args[0]:
        raise ValueError("invalid agent command arguments")
    executable = shutil.which(args[0])
    if executable is None:
        raise AgentError("agent executable not found")
    if os.name == "nt" and Path(executable).suffix.lower() in {".cmd", ".bat"}:
        raise AgentError("use an executable or Python client, not a Windows command script")
    return [executable, *args[1:]]


class Process:
    """Bound blocking pipe I/O on Windows and Unix, including startup and the final EOF."""

    def __init__(self, argv, timeout):
        self.argv = _arguments(argv)
        if type(timeout) not in (float, int) or not 0 < timeout <= 3600:
            raise ValueError("timeout must be positive and at most 3600 seconds")
        self.timeout = timeout
        self.count = 0
        self.process = None
        self.requests = Queue()
        self.responses = Queue()

    def __enter__(self):
        return self

    def _start(self):
        # Start only after the study has accepted the case selection.
        try:
            self.process = subprocess.Popen(
                self.argv,
                shell=False,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise AgentError("could not start agent executable") from exc
        self.io = Thread(target=self._serve, daemon=True)
        self.io.start()

    def _serve(self):
        proc = self.process
        try:
            with proc.stdin, proc.stdout:
                while (message := self.requests.get()) is not None:
                    proc.stdin.write(message)
                    proc.stdin.flush()
                    self.responses.put(proc.stdout.readline(MAX_REPLY + 3))
                proc.stdin.close()
                self.responses.put(proc.stdout.read(1))
        except (OSError, ValueError):
            self.responses.put(None)

    def _exchange(self, data):
        self.requests.put(data)
        try:
            reply = self.responses.get(timeout=self.timeout)
        except Empty as exc:
            stage = "closing after the last reply" if data is None else f"waiting for reply {self.count}"
            raise AgentError(f"agent timed out {stage} ({self.timeout:g}s)") from exc
        if reply is None or (data is not None and not reply):
            try:
                code = self.process.wait(timeout=min(0.2, self.timeout))
            except subprocess.TimeoutExpired:
                code = None
            detail = "" if code is None else f" (exit code {code})"
            raise AgentError(f"agent stopped before completing reply {self.count}{detail}")
        return reply

    def __call__(self, packet):
        if self.process is None:
            self._start()
        self.count += 1
        raw = self._exchange(_encode(packet) + b"\n")
        if not raw.endswith(b"\n"):
            if len(raw) > MAX_REPLY:
                raise AgentError(f"reply {self.count} exceeds {MAX_REPLY} bytes")
            raise AgentError(f"reply {self.count} ended without a newline")
        return _decode(raw[:-1].removesuffix(b"\r"), self.count)

    def __exit__(self, exc_type, exc, traceback):
        proc = self.process
        if proc is None:
            return
        try:
            if exc_type is None:
                if self._exchange(None):
                    raise AgentError("unexpected extra output after the last reply")
                try:
                    code = proc.wait(timeout=self.timeout)
                except subprocess.TimeoutExpired as err:
                    raise AgentError("agent timed out during shutdown") from err
                if code:
                    raise AgentError(f"agent exited with code {code} after its last reply")
        finally:
            self.requests.put(None)
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            self.io.join(timeout=1)
