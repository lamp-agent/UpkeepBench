"""Read only pinned upstream files and run each synthetic case in a fresh Node process."""

from __future__ import annotations

import os
import shutil
import subprocess
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from ...incidents import sources
from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse

ARTIFACTS = Path("studies/fieldchecks/openclaw")
DEFAULT_CACHE = Path("runs/v19-openclaw/cache")
PROBE = Path(__file__).with_name("probe.mjs")
LOCK = "65c1c392ad66cbe13d57a998127a91b021f2abbcc3a3eebfd4a213666fbab7ef"


def _probe():
    return PROBE.read_text(encoding="utf8")


def manifest():
    data = parse((ARTIFACTS / "sources.json").read_bytes())
    if hash_value(data) != LOCK or sha256(_probe().encode()).hexdigest() != data["driver"]:
        raise ValueError("source manifest or probe changed")
    return data


def _checkout(folder, spec):
    """Accept full or partial clones. Never request missing blobs from a remote."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(folder.resolve(strict=True)), "--no-replace-objects", *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=env,
            timeout=20,
            check=True,
        ).stdout

    files = spec["files"]
    entries = git("ls-tree", "-rz", "--full-tree", spec["revision"], "--", *files)
    lines = {line.decode() for line in entries.split(b"\0") if line}
    if lines != {f"100644 blob {desc['blob']}\t{path}" for path, desc in files.items()}:
        raise ValueError("checkout differs from pinned Git tree")
    data = {}
    for path, desc in files.items():
        try:
            data[path] = git("cat-file", "blob", desc["blob"])
        except subprocess.CalledProcessError:
            # A treeless checkout can lack some blobs. Try the verified cache instead.
            continue
    return data


def acquire(*, cache=DEFAULT_CACHE, checkout=None, download=False):
    spec = manifest()
    retained = _checkout(checkout, spec) if checkout is not None else {}
    records = {}
    for path, row in spec["files"].items():
        expected = {k: row[k] for k in ("bytes", "sha256")}
        url = f"https://raw.githubusercontent.com/openclaw/openclaw/{spec['revision']}/{path}"
        data = (
            retained[path]
            if path in retained
            else sources.cached(url, cache, expected, path, download=download)
        )
        if sources.fingerprint(data) != expected:
            raise ValueError(f"unexpected OpenClaw bytes at {path}")
        records[path] = data.decode("utf8")
    return records


def capture(cases, *, cache=DEFAULT_CACHE, checkout=None, reverse=False):
    """Send source bytes and public work orders only. Do not inherit host Node options."""
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node with permissions, SQLite and TypeScript support required")
    files = acquire(cache=cache, checkout=checkout)
    driver = _probe()
    if sha256(driver.encode()).hexdigest() != manifest()["driver"]:
        raise ValueError("changed OpenClaw probe")
    env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR")}
    raw, runtime = {}, None
    for name, case in reversed(cases) if reverse else cases:
        packet = {"incident": name, "input": case["input"], "sources": files}
        with TemporaryDirectory(prefix="claw-check-") as workspace:
            process = subprocess.run(
                [node, "--permission", "--input-type=module", "--eval", driver],
                cwd=workspace,
                env=env,
                input=canonical(packet).encode(),
                timeout=25,
                capture_output=True,
            )
        if process.returncode:
            raise RuntimeError(f"OpenClaw probe failed for {name}/{case['id']}. Check Node support.")
        row = parse(process.stdout)
        if runtime is not None and row["runtime"] != runtime:
            raise ValueError("Node or SQLite changed during replay")
        runtime = row["runtime"]
        raw.setdefault(name, {})[case["id"]] = row["observation"]
    return {"runtime": runtime, "observations": raw}
