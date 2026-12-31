"""Cold reads of Hermes' file stores. Only reviewed, revision-locked modules run in workers."""

from __future__ import annotations

import ast
import os
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from ...incidents import catalog, sources
from ...lab.guest import canonical, parse
from . import CACHE, HERE, MANIFEST, REPO, REVISION, ROOT, manifest, verify

CONFIG = "hermes_cli/config.py"


def configuration(data):
    """Keep the two called functions verbatim. Import the helpers they use from the same revision."""
    text = data.decode("utf8")
    names = ("_secure_dir", "_secure_file")
    functions = [
        ast.get_source_segment(text, node)
        for node in ast.parse(text).body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    if len(functions) != 2:
        raise ValueError("unexpected configuration module")
    return (
        "import os\nfrom pathlib import Path\n"
        "from hermes_constants import apply_secure_dir_policy, _container_or_chmod_skipped\n"
        "from hermes_cli.config_backend import file_mode_manager\n" + "\n".join(functions) + "\n"
    ).encode()


def acquire(cache=CACHE, *, download=False):
    plan = manifest()
    return {
        name: sources.cached(
            f"https://raw.githubusercontent.com/{REPO}/{REVISION}/{name}",
            cache,
            spec,
            "Hermes / " + name,
            download=download,
        )
        for name, spec in plan["files"].items()
    }


def _install(root, files, paths, incident):
    (root / "work/home").mkdir(parents=True)
    (root / "worker.py").write_bytes((HERE / "worker.py").read_bytes())
    (root / "probe.py").write_bytes(incident.probe.encode())
    for name in paths:
        path = root / "src" / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(configuration(files[name]) if name == CONFIG else files[name])
    # A single fixed-offset TZif zone lets stdlib zoneinfo use UTC even on hosts without tzdata.
    (root / "zones").mkdir()
    (root / "zones/UTC").write_bytes(
        b"TZif" + bytes(16) + struct.pack(">6I", 0, 0, 0, 0, 1, 4) + bytes(6) + b"UTC\0"
    )


def _step(root, kind, phase, params):
    cwd = root / "work"
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    env.update(
        HOME=str(cwd / "home"),
        USERPROFILE=str(cwd / "home"),
        HERMES_HOME=str(cwd / "profile"),
        HERMES_BUNDLED_SKILLS=str(cwd / "bundle"),
        HERMES_TIMEZONE="UTC",
        PYTHONTZPATH=str(root / "zones"),
        TZ="UTC",
        HERMES_SKIP_CHMOD="1",
        TEMP=str(cwd),
        TMP=str(cwd),
        TMPDIR=str(cwd),
    )
    result = subprocess.run(
        [sys.executable, "-IBS", "-X", "utf8", str(root / "worker.py")],
        input=canonical({"kind": kind, "phase": phase, "input": params}).encode(),
        cwd=cwd,
        env=env,
        timeout=40,
        capture_output=True,
    )
    if result.returncode:
        details = result.stderr.decode("utf8", errors="replace").splitlines()
        reason = details[-1].partition(":")[0] if details else "no output"
        raise RuntimeError(f"Hermes {kind} {phase} failed ({reason})")
    return parse(result.stdout)


def _cron(root, params):
    hot = _step(root, "cron", "mark", params)
    path = root / "work/profile/cron/jobs.json"
    raw = path.read_bytes()
    cold = _step(root, "cron", "read", params)
    if path.read_bytes() != raw or canonical(cold) != canonical(parse(raw)["jobs"]):
        raise ValueError("the cold reader disagreed with the job store")
    return {"original": hot, "disk": parse(raw), "reopened": cold}


def _skill_tree(root):
    path = root / "work/profile/skills"
    return {
        target.relative_to(path).as_posix(): target.read_text(encoding="utf8")
        for target in path.rglob("*")
        if target.name in (".bundled_manifest", "SKILL.md") and target.is_file()
    }


def _skill(root, kind, params):
    rows = {}
    for phase in ("start", "resolve", "repeat"):
        changes = _step(root, kind, phase, params)
        rows[phase] = {
            "result": changes,
            "files": _skill_tree(root),
            "backup_present": (root / "work/profile/skills/notes.bak").exists(),
        }
    return rows


def rerun(cache=CACHE, *, reverse=False):
    """Each case gets fresh copies. Within a case, only the work directory survives a restart."""
    if sys.version_info[:2] < (3, 12):
        raise RuntimeError("the pinned Hermes sources need Python 3.12+ for a fresh run")
    plan = manifest()
    files = acquire(cache)
    if sources.fingerprint(configuration(files[CONFIG])) != plan["projection"]:
        raise ValueError("configuration functions changed")
    report = {"protocol": MANIFEST, "revision": REVISION, "conditions": {}}
    cases = []
    for kind in ("cron", "backup", "collision"):
        incident = catalog.read_incident("hermes-" + kind)
        for case in incident.cases:
            cases.append((kind, incident, case))
    # With all other imports available, omitting only the two config functions must stop the write.
    cases.append(("omit", cases[0][1], cases[0][2]))
    ROOT.mkdir(exist_ok=True, parents=True)
    for kind, incident, case in reversed(cases) if reverse else cases:
        paths = plan["skills"] if kind in ("backup", "collision") else plan["cron"]
        with TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder).resolve()
            _install(root, files, [n for n in paths if kind != "omit" or n != CONFIG], incident)
            if kind == "omit":
                report["without_config"] = _step(root, "cron", "omit", case["input"])
                continue
            observed = (
                _cron(root, case["input"]) if kind == "cron" else _skill(root, kind, case["input"])
            )
            report["conditions"][kind + "/" + case["id"]] = observed
    verify(report)
    return report
