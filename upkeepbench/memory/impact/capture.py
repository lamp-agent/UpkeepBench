"""Read commit blobs and run each workspace in two separate offline processes."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ...incidents import catalog, runtime, snapshot, sources
from ...lab.guest import parse
from .. import storage
from . import fixtures

PROBE = Path(__file__).with_name("probe.py")


def profiles():
    original, lock, _ = storage.backend()
    code = PROBE.read_text(encoding="utf8")
    table = parse((snapshot.ADAPTERS / "snapshot.json").read_bytes())
    current = table["profiles"][storage.BACKEND]
    prefix = (snapshot.ADAPTERS / "nano-memory.py").read_text(encoding="utf8")
    newer = {**original.spec, "files": current["files"], "scope": current["scope"]}
    catalog.validate(newer)
    return {
        "original": catalog.Incident(original.spec, code, "python"),
        "expanded": catalog.Incident(newer, prefix + "\n" + code, "python"),
    }, lock


def verify_origin(origin):
    if not isinstance(origin, dict) or set(origin) != {"revision", "profile", "files"}:
        raise ValueError("missing source inventory")
    sha = origin["revision"]
    if not isinstance(sha, str) or not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("use a full lower-case Git commit ID")
    choices, pinned = profiles()
    item = choices.get(origin["profile"])
    files = origin["files"]
    if item is None or not isinstance(files, dict) or set(files) != set(item.spec["files"]):
        raise ValueError("incomplete source inventory")
    for desc in files.values():
        sources.validate_fingerprint(desc)
    for side in catalog.SIDES:
        if sha == item.spec[side] and files != pinned[side]:
            raise ValueError("files differ from the pinned commit")
    return item


def select(checkout, revision):
    """Use one complete import list from a single commit. Never mix versions."""
    choices, _ = profiles()
    for name, item in choices.items():
        files = sources.revision_files(item, checkout, revision)
        if set(files) == set(item.spec["files"]):
            origin = {
                "revision": revision,
                "profile": name,
                "files": {key: sources.fingerprint(blob) for key, blob in files.items()},
            }
            verify_origin(origin)
            return origin, files
    raise ValueError(f"{revision[:12]} does not contain either supported Nanobot import list")


def _trial(item, files, row):
    request = {"files": storage.disk(row["view"]), "compact": True}
    committed = runtime.run(item, files, request)
    if fixtures.assess(row, committed, committed)["problems"] == [fixtures.UNREADABLE]:
        raise ValueError("unrecognized compaction result")
    resumed = runtime.run(item, files, {"files": storage.disk(committed), "compact": False})
    if fixtures.assess(row, committed, resumed)["problems"] == [fixtures.UNREADABLE]:
        raise ValueError("unrecognized restart result")
    return {"committed": committed, "reopened": resumed}


def measure(source, panel, workers):
    origin, files = source
    item = verify_origin(origin)
    if origin["files"] != {p: sources.fingerprint(b) for p, b in files.items()}:
        raise ValueError("source bytes changed")
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("choose 1 to 8 workers")
    names = sorted(panel)

    def trial(key):
        try:
            return _trial(item, files, panel[key])
        except (runtime.ProbeError, ValueError) as exc:
            raise ValueError(
                f"cannot read {origin['revision'][:12]} on {key}. Check file format and imports."
            ) from exc

    # One preflight keeps incompatible revisions from launching the entire matrix.
    observed = {names[0]: trial(names[0])}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        observed.update(zip(names[1:], pool.map(trial, names[1:]), strict=True))
    return {"origin": origin, "observations": observed}
