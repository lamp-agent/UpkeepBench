"""Bind the installed engine and the separately distributed public evidence to a lock."""

from __future__ import annotations

import re
from hashlib import sha256
from pathlib import Path

from .. import __version__
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse

SCHEMA = "upkeepbench.release.inventory/1"
PACKAGE = Path(__file__).resolve().parent.parent
LOCKNAME = "release/protocol.json"
LOCK = PACKAGE / LOCKNAME
PACKAGE_EXTENSIONS = frozenset({".py", ".json", ".mjs", ".txt"})
PUBLIC_EXTENSIONS = PACKAGE_EXTENSIONS | {
    ".md",
    ".png",
    ".svg",
    ".jpg",
    ".html",
    ".pdf",
    ".jsonl",
    ".csv",
    ".yml",
    ".yaml",
    ".toml",
    ".js",
    ".sh",
    ".ps1",
    ".tsv",
    ".rst",
}
BINARY = frozenset({".png", ".jpg", ".pdf"})
PUBLIC_ROOTS = ("scripts", "tests", "studies", "docs", "examples", ".github")
TOP = (
    "pyproject.toml",
    "CITATION.cff",
    "CONTRIBUTING.md",
    "LICENSE",
    "README.md",
    "README.zh-CN.md",
    ".gitattributes",
    ".gitignore",
)
IGNORED = frozenset({"__pycache__", ".ruff_cache", ".pytest_cache", ".mypy_cache"})


def _fingerprint(path, *, neutral=False):
    if not path.is_file() or path.is_symlink():
        raise ValueError("expected a regular release file")
    h = sha256()
    if neutral:
        # Package metadata may change between a preview and a release candidate.
        data = path.read_bytes().replace(b"\r\n", b"\n")
        data, changed = re.subn(
            rb'^__version__ = "[^"\r\n]+"$',
            b'__version__ = "<version>"',
            data,
            flags=re.MULTILINE,
        )
        if changed != 1:
            raise ValueError("expected one package version declaration")
        h.update(data)
    elif path.suffix in BINARY:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(chunk)
    else:
        h.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def _files(root, extensions):
    if not root.is_dir() or root.is_symlink():
        raise ValueError("expected a release directory")
    for entry in sorted(root.iterdir()):
        if entry.name in IGNORED:
            continue
        if entry.is_symlink():
            raise ValueError("release inventory cannot follow a symbolic link")
        if entry.is_dir():
            yield from _files(entry, extensions)
        elif entry.suffix.lower() in extensions:
            yield entry


def _engine(package):
    hashes = {}
    for f in _files(package, PACKAGE_EXTENSIONS):
        key = f.relative_to(package).as_posix()
        if key != LOCKNAME:
            hashes[key] = _fingerprint(f)
    return hashes


def _public(root):
    hashes = {k: _fingerprint(root / k) for k in TOP}
    for name in PUBLIC_ROOTS:
        for file in _files(root / name, PUBLIC_EXTENSIONS):
            hashes[file.relative_to(root).as_posix()] = _fingerprint(file)
    # Author guides are included in the source inventory, outside the executable set.
    for file in _files(root / "upkeepbench", PUBLIC_EXTENSIONS - PACKAGE_EXTENSIONS):
        hashes[file.relative_to(root).as_posix()] = _fingerprint(file)
    return hashes


def _evaluation_id(package, files):
    # Exclude the publication tools. Every scorer, task, control and response
    # contract stays in scope, including their bundled data and dependency lists.
    content = {k: v for k, v in files.items() if not k.startswith("release/")}
    content["__init__.py"] = _fingerprint(package / "__init__.py", neutral=True)
    return hash_value(content)


def current_protocol():
    """Identify the installed evaluation code even when preparing a new inventory."""
    return _evaluation_id(PACKAGE, _engine(PACKAGE))


def propose(root):
    """Build a reviewable lock from a clean, public source tree. No files are written."""
    root = Path(root)
    package = root / "upkeepbench"
    files = _engine(package)
    metadata = (root / "pyproject.toml").read_text(encoding="utf8")
    if (
        f'version = "{__version__}"' not in metadata.splitlines()
        or f'__version__ = "{__version__}"'
        not in (package / "__init__.py").read_text(encoding="utf8").splitlines()
    ):
        raise ValueError("source, installed version and project metadata must match")
    body = {
        "schema": SCHEMA,
        "package_version": __version__,
        "protocol_id": _evaluation_id(package, files),
        "package": files,
        "public": _public(root),
    }
    return {**body, "release_id": hash_value(body)}


def _read(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing or invalid protocol inventory")
    try:
        result = parse(path.read_bytes())
    except (ValueError, RecursionError, OverflowError):
        raise ValueError("invalid inventory JSON") from None
    keys = {
        "schema",
        "package_version",
        "protocol_id",
        "release_id",
        "package",
        "public",
    }
    if (
        not isinstance(result, dict)
        or set(result) != keys
        or result["schema"] != SCHEMA
        or result["package_version"] != __version__
        or not all(
            isinstance(result[k], dict) and result[k] for k in ("public", "package")
        )
        or not all(
            type(value) is str and re.fullmatch("[0-9a-f]{64}", value)
            for value in (
                result["protocol_id"],
                result["release_id"],
                *result["package"].values(),
                *result["public"].values(),
            )
        )
        or hash_value({k: result[k] for k in keys - {"release_id"}})
        != result["release_id"]
    ):
        raise ValueError("different or invalid release lock")
    return result


def _compare(scope, recorded, observed):
    if recorded == observed:
        return
    missing = sorted(set(recorded) - set(observed))
    added = set(observed) - set(recorded)
    changed = sorted(
        k for k in observed.keys() & recorded.keys() if observed[k] != recorded[k]
    )
    # A mismatched lock can also contain private names. Report only counts.
    raise ValueError(
        f"{scope} differs: {len(missing)} missing, {len(changed)} changed, "
        f"{len(added)} extra"
    )


def describe(lock, *, source):
    return {
        "package_version": lock["package_version"],
        "protocol_id": lock["protocol_id"],
        "release_id": lock["release_id"],
        "package_files": len(lock["package"]),
        "public_files": len(lock["public"]),
        "source_checked": source,
    }


def check(*, source=None):
    """Verify the installation and, if supplied, an independently unpacked source tree."""
    expected = _read(LOCK)
    installed = _engine(PACKAGE)
    _compare("installed package", expected["package"], installed)
    if expected["protocol_id"] != _evaluation_id(PACKAGE, installed):
        raise ValueError("different evaluation protocol")
    if source is not None:
        root = Path(source)
        other = _read(root / "upkeepbench" / LOCKNAME)
        if canonical(other) != canonical(expected):
            raise ValueError("source and installed locks differ")
        _compare("source package", expected["package"], _engine(root / "upkeepbench"))
        _compare("public files", expected["public"], _public(root))
    return describe(expected, source=source is not None)
