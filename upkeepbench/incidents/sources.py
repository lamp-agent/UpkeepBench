"""Acquire pinned, full upstream source files. No checkout, installation or host import."""

from __future__ import annotations

import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import urlopen

from .catalog import SIDES, Incident, valid_path

MAX_BYTES = 2 * 1024 * 1024


def url(incident: Incident, side, path):
    if side not in SIDES or not valid_path(path) or path not in incident.spec["files"]:
        raise ValueError("unlisted source")
    return f"https://raw.githubusercontent.com/{incident.spec['repo']}/{incident.spec[side]}/{path}"


def fingerprint(data: bytes):
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("unexpected upstream file size")
    return {"bytes": len(data), "sha256": sha256(data).hexdigest()}


def validate_fingerprint(item):
    if (
        not isinstance(item, dict)
        or set(item) != {"bytes", "sha256"}
        or type(item["bytes"]) is not int
        or not 0 < item["bytes"] <= MAX_BYTES
        or not isinstance(item["sha256"], str)
        or not re.fullmatch("[0-9a-f]{64}", item["sha256"])
    ):
        raise ValueError("invalid source fingerprint")


def _download(link):
    for attempt in range(3):
        try:
            with urlopen(link, timeout=35) as stream:
                if not stream.geturl().startswith("https://raw.githubusercontent.com/"):
                    raise ValueError("unexpected source redirect")
                return stream.read(MAX_BYTES + 1)
        except OSError as exc:
            delay = 2**attempt
            if isinstance(exc, HTTPError):
                retry = exc.headers.get("Retry-After", "")
                if exc.code not in (429, 500, 502, 503, 504) or (
                    retry and (not retry.isdecimal() or int(retry) > 60)
                ):
                    raise
                delay = max(10 if exc.code == 429 else delay, int(retry or "0"))
            if attempt == 2:
                raise
            time.sleep(delay)


def _file(task):
    incident, side, path, cache, expected, download = task
    link = url(incident, side, path)
    data = cached(link, cache, expected, f"{incident.name}/{side}/{path}", download=download)
    return side, path, data


def cached(link, cache, expected, label, *, download=False):
    if not link.startswith("https://raw.githubusercontent.com/"):
        raise ValueError("unexpected source URL")
    validate_fingerprint(expected)
    dest = cache / (sha256(link.encode()).hexdigest() + ".source")
    exists = dest.is_file()
    if not exists and not download:
        raise FileNotFoundError(f"missing {label}, fetch sources first")
    if exists:
        with dest.open("rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    else:
        data = _download(link)
    actual = fingerprint(data)
    if actual != expected:
        raise ValueError(f"source mismatch for {label}")
    if not exists:
        _store(dest, data)
    return data


def _store(dest, data):
    dest.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=dest.parent, delete=False) as output:
        output.write(data)
    temp = Path(output.name)
    try:
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)


def import_checkout(incident, checkout, cache, lock):
    by_side = {s: revision_files(incident, checkout, incident.spec[s]) for s in SIDES}
    if identify(by_side) != lock:
        raise ValueError("Git sources do not match archive for " + incident.name)
    for side in SIDES:
        for path, data in by_side[side].items():
            key = sha256(url(incident, side, path).encode()).hexdigest()
            dest = cache / (key + ".source")
            if not dest.exists():
                _store(dest, data)


def materialize(incident, cache, lock, *, download=False):
    if lock is None:
        raise ValueError("source hashes required")
    tasks = [
        (incident, side, path, cache, lock[side][path], download)
        for side in SIDES
        for path in incident.spec["files"]
    ]
    records = {s: {} for s in SIDES}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for side, key, data in pool.map(_file, tasks):
            records[side][key] = data
    if records["before"] == records["after"]:
        raise ValueError("no upstream source change")
    return records


def identify(files):
    return {s: {k: fingerprint(v) for k, v in files[s].items()} for s in SIDES}


def revision_files(incident, checkout, revision):
    """Read just the selected blobs, ignoring local edits and Git replacement refs."""
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("revision must be a full 40-character commit ID")

    def git(*args):
        env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
            env.pop(key, None)
        return subprocess.run(
            ["git", "-C", str(checkout.resolve(strict=True)), "--no-replace-objects", *args],
            env=env,
            timeout=30,
            capture_output=True,
            check=True,
            stdin=subprocess.DEVNULL,
        ).stdout

    if git("cat-file", "-t", revision).strip() != b"commit":
        raise ValueError("expected a commit")
    if not all(map(valid_path, incident.spec["files"])):
        raise ValueError("invalid probe path")
    tree = git("ls-tree", "-r", "-z", "--full-tree", revision, "--", *incident.spec["files"])
    result = {}
    for row in tree.split(b"\0"):
        if not row:
            continue
        info, path = row.decode("utf8").split("\t", 1)
        mode, kind, key = info.split()
        if path not in incident.spec["files"] or kind != "blob" or mode not in ("100644", "100755"):
            continue
        if not 0 < int(git("cat-file", "-s", key)) <= MAX_BYTES:
            raise ValueError(f"empty or oversize blob {path}")
        result[path] = git("cat-file", "blob", key)
        fingerprint(result[path])
    return result
