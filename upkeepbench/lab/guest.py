"""Stateless output capture for reviewed fixtures and isolated candidate execution."""
from __future__ import annotations


import json
from pathlib import Path
import subprocess
import sys
import tempfile


LIMIT = 32768


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"repeated key {key!r}")
        result[key] = value
    return result


def _invalid(value):
    raise ValueError(f"nonfinite number: {value}")


def parse(text):
    return json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def _one(job, *, timeout=3):
    # Only requests and installed files cross this boundary. Never send graders or expected values.
    files, request = job
    with tempfile.TemporaryDirectory(prefix="state-") as tmp:
        for key in ("memory.json", "bindings.json", "skill.py"):
            Path(tmp, key).write_bytes(files[key].encode("utf-8"))
        try:
            with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
                run = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", "skill.py"],
                                     input=canonical(request).encode(), cwd=tmp, stdout=output,
                                     stderr=errors, timeout=timeout, check=False)
                output.seek(0)
                raw = output.read(LIMIT + 1)
                if run.returncode:
                    errors.seek(0)
                    return {"error": "skill failed", "detail": errors.read(800).decode("utf-8", "replace")}
                if len(raw) > LIMIT:
                    return {"error": "result too large"}
                value = parse(raw.decode("utf-8"))
                canonical(value)  # also reject overflow of a finite JSON number
                return {"value": value}
        except subprocess.TimeoutExpired:
            return {"error": "skill timeout"}
        except (ValueError, RecursionError):
            return {"error": "invalid output JSON"}


def _guest():
    payload = parse(sys.stdin.buffer.read())
    print(canonical([_one(job) for job in payload]))


if __name__ == "__main__":
    _guest()
