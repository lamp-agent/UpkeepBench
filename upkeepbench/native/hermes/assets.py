"""Verify a small allowlist of upstream files before staging any executable code."""

from __future__ import annotations

import re
import shutil
import tarfile
import tempfile
from hashlib import sha256
from pathlib import Path

from ...lab.catalog import hash_value

ROOT = Path(__file__).resolve().parent
SCRATCH = Path("runs/v15-hermes")
COMMIT = "7c63c246137df0468a2c0207c693063caf95412b"
SOURCE = "a3ed76f984936c7c5a84debaf4aa694ffa65157bd8ded52876db3790869f9985"
ARCHIVE = SCRATCH / f"{COMMIT}.tar.gz"
URL = f"https://codeload.github.com/NousResearch/hermes-agent/tar.gz/{COMMIT}"
MAX_BYTES = 25_000_000


def _sources(path):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("unexpected Hermes archive size")
    files = (ROOT / "sources.txt").read_text(encoding="utf8").splitlines()
    if files != sorted(set(files)) or not all(
        re.fullmatch(r"(?:[a-z_]+/)*[a-z_0-9]+\.py", name) for name in files
    ):
        raise ValueError("invalid Hermes source manifest")
    wanted = {f"hermes-agent-{COMMIT}/{name}": name for name in files}
    content = {}
    with tarfile.open(path, mode="r|gz") as archive:
        if archive.pax_headers.get("comment") != COMMIT:
            raise ValueError("different Hermes source revision")
        for entry in archive:
            if entry.name not in wanted:
                continue
            name = wanted[entry.name]
            if not entry.isfile() or entry.size > 1_000_000 or name in content:
                raise ValueError("unexpected Hermes archive member")
            content[name] = archive.extractfile(entry).read()
    if sorted(content) != files:
        raise ValueError("missing Hermes source file")
    if hash_value({k: sha256(v).hexdigest() for k, v in content.items()}) != SOURCE:
        raise ValueError("Hermes source changed")
    return content


def prepare(path=ARCHIVE):
    if path.exists():
        _sources(path)
        return
    from urllib.request import urlopen

    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        candidate = Path(folder) / "hermes.tar.gz"
        with urlopen(URL, timeout=90) as response, candidate.open("xb") as out:
            if response.geturl() != URL:
                raise ValueError("unexpected archive redirect")
            for part in iter(lambda: response.read(1024 * 1024), b""):
                if out.tell() + len(part) > MAX_BYTES:
                    raise ValueError("unexpected archive size")
                out.write(part)
        _sources(candidate)
        with candidate.open("rb") as stream, path.open("xb") as dest:
            shutil.copyfileobj(stream, dest)


def stage(root, archive):
    for name, data in _sources(archive).items():
        path = root / "source" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as target:
            target.write(data)


def validate_runtime(runtime):
    if not isinstance(runtime, dict) or set(runtime) != {"python", "platform", "versions"}:
        raise ValueError("missing interpreter evidence")
    if runtime["platform"] not in ("linux", "win32", "darwin") or not re.fullmatch(
        r"3\.12\.\d+", runtime["python"]
    ):
        raise ValueError("expected CPython 3.12 on a desktop platform")
    wanted = dict(
        line.split()[0].split("==")
        for line in (ROOT / "requirements.txt").read_text(encoding="utf8").splitlines()
        if line and line[0] not in " #"
    )
    if runtime["versions"] != wanted:
        raise ValueError("installed dependencies differ from the lock")
