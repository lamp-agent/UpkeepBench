"""One local call at a time, with no access to the coordinator's labels."""

from __future__ import annotations

import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from ...incidents.study import save
from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from ...watch.collect import check_server, request, validate
from .. import runner
from . import protocol


def _record(content, elapsed, *, finish="stop", prompt=0, completion=0):
    result = {
        "content": content,
        "finish": finish,
        "usage": {"prompt_tokens": prompt, "completion_tokens": completion, "elapsed_ms": elapsed},
    }
    validate(result, protocol.TOKEN_LIMIT)
    return result


class Client(runner.Client):
    """Run a trusted adapter in a new process and a temporary working directory."""

    def __call__(self, _tag, _turn, body):
        start = perf_counter()
        with TemporaryDirectory(prefix="batch-client-") as cwd:
            completed = subprocess.run(
                [sys.executable, "-IB", "-X", "utf8", str(self.path)],
                cwd=cwd,
                input=canonical(protocol.wire(body)).encode("utf-8"),
                capture_output=True,
                timeout=240,
                check=False,
            )
        if completed.returncode or len(completed.stdout) > 8192:
            raise RuntimeError("adapter failed or output exceeded 8 KiB")
        return _record(completed.stdout.decode("utf8"), round(1000 * (perf_counter() - start)))


class Local(runner.Local):
    """Reuse only a completed call for the very same occurrence of a resumed collection."""

    def __call__(self, tag, turn, body):
        message = protocol.request(body)
        digest = hash_value(message)
        path = self.path / f"{tag}-{turn}.json"
        if not path.exists():
            if check_server(self.port, self.weights) != self.meta["server"]:
                raise ValueError("changed model server")
            start = perf_counter()
            reply = request(self.port, message)
            elapsed = round(1000 * (perf_counter() - start))
            choice, usage = reply["choices"][0], reply["usage"]
            row = _record(
                choice["message"]["content"],
                elapsed,
                finish=choice["finish_reason"],
                prompt=usage["prompt_tokens"],
                completion=usage["completion_tokens"],
            )
            save(path, {"request": digest, "record": row})
        stored = parse(path.read_bytes())
        if (
            not isinstance(stored, dict)
            or set(stored) != {"request", "record"}
            or stored["request"] != digest
        ):
            raise ValueError("resumed call does not match this decision")
        validate(stored["record"], protocol.TOKEN_LIMIT)
        return stored["record"]
