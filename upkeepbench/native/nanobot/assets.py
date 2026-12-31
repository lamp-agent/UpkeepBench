"""Resolve immutable upstream source and a local tokenizer without installing a service."""

from __future__ import annotations

import io
import os
import re
import subprocess
import tarfile
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMMIT = "7fd28c9f061a3f8d57ccc1b173588e136224321f"
SOURCE = "863df3fe871224de78c25c00a8b0aa10d2ca8c1ebfd487bcb3f10d8b71865805"
TOKENIZER_URL = "https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken"
TOKENIZER = "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"
TOKENIZER_KEY = "9b5ad71b2ce5302211f9c61530b329a4922fc6a4"
SCRATCH = Path("runs/v15-nanobot")
DEFAULT_TOKENIZER = SCRATCH / "cl100k_base.tiktoken"


def _tokenizer(data):
    if sha256(data).hexdigest() != TOKENIZER:
        raise ValueError("unexpected cl100k_base tokenizer")
    return data


def prepare(path):
    if path.exists():
        _tokenizer(path.read_bytes())
        return
    from urllib.request import urlopen

    with urlopen(TOKENIZER_URL, timeout=60) as response:
        data = _tokenizer(response.read(2_000_000))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)


def _sources(checkout):
    git = [
        "git",
        "--no-replace-objects",
        "-c",
        "core.autocrlf=false",
        "-c",
        "core.eol=lf",
        "-C",
        str(checkout.resolve(strict=True)),
    ]
    archive = subprocess.run(
        [*git, "archive", "--format=tar", COMMIT, "nanobot", "pyproject.toml"],
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"},
        capture_output=True,
        check=True,
        timeout=90,
    ).stdout
    files = {}
    with tarfile.open(mode="r:", fileobj=io.BytesIO(archive)) as stream:
        for item in stream:
            name = item.name
            if not item.isfile() or not (name.endswith((".py", ".md")) or name == "pyproject.toml"):
                continue
            if name in files:
                raise ValueError("duplicate source path")
            files[name] = stream.extractfile(item).read()
    digest = sha256()
    for name, data in sorted(files.items()):
        digest.update(name.encode() + b"\0" + sha256(data).digest())
    if len(files) != 369 or digest.hexdigest() != SOURCE:
        raise ValueError("Nanobot source differs from the locked release")
    return files


def stage(root, checkout, tokenizer):
    for name, data in _sources(checkout).items():
        path = root / "source" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    cache = root / "tokenizer"
    cache.mkdir()
    (cache / TOKENIZER_KEY).write_bytes(_tokenizer(tokenizer.read_bytes()))


def validate_runtime(runtime):
    if not isinstance(runtime, dict) or set(runtime) != {"python", "platform", "versions"}:
        raise ValueError("missing interpreter evidence")
    target = runtime["platform"]
    if target not in ("linux", "win32", "darwin") or not re.fullmatch(r"3\.12\.\d+", runtime["python"]):
        raise ValueError("this integration uses CPython 3.12 on a desktop platform")
    wanted = {}
    for line in (ROOT / "requirements.txt").read_text(encoding="utf8").splitlines():
        if line and line[0] not in " #":
            req, _, marker = line.removesuffix("\\").strip().partition(" ; ")
            if marker == "platform_python_implementation != 'CPython'":
                continue
            if marker == "sys_platform == 'win32'" and target != "win32":
                continue
            name, version = req.split("==")
            wanted[name] = version
    if wanted != runtime["versions"]:
        raise ValueError("installed dependencies differ from the lock")
