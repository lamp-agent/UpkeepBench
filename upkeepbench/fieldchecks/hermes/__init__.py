"""Evidence for Hermes schedules and skill recovery at the original follow-up revision."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from ...incidents import catalog, snapshot, sources
from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse

HERE = Path(__file__).resolve().parent
STUDY = Path("studies/fieldchecks/hermes")
ROOT = Path("runs/v18-hermes")
CACHE = ROOT / "sources"
REPO = "NousResearch/hermes-agent"
REVISION = "77547537b604293eceae8d81e5a6a216e1b51ee6"
MANIFEST = "fb97e037c5885775fa7a0a93a6f440b4d462be681fc34d9685f207d8f50daf23"
RECEIPT = "0daf769f04b3e98cfca3de84aa9d02298488f173d2caf87fab2603f3d2715d14"
KINDS = ("cron", "backup", "collision")


def _same(actual, wanted, label):
    if canonical(actual) != canonical(wanted):
        raise ValueError(f"Hermes {label} changed")


def manifest():
    plan = parse((STUDY / "manifest.json").read_bytes())
    _same(hash_value(plan), MANIFEST, "source list")
    _same((plan["repo"], plan["revision"]), (REPO, REVISION), "revision")
    old = parse((catalog.ROOT / "snapshot.json").read_bytes())
    _same(hash_value(old), snapshot.RECEIPT, "original snapshot")
    targets = parse((snapshot.ADAPTERS / "snapshot.json").read_bytes())["targets"]
    _same(targets[REPO], REVISION, "follow-up commit")
    for kind in KINDS:
        label = "hermes-" + kind
        incident = catalog.read_incident(label)
        _same(incident.identity, plan["incidents"][kind], "case or probe")
        previous = old["direct" if kind == "cron" else "adapted"][label]["files"]
        for path, fingerprint in previous.items():
            _same(plan["files"][path], fingerprint, path)
    _same(sorted(set(plan["cron"] + plan["skills"])), sorted(plan["files"]), "source coverage")
    for name, spec in plan["files"].items():
        if not catalog.valid_path(name) or not name.endswith(".py"):
            raise ValueError("invalid source name")
        sources.validate_fingerprint(spec)
    for name in ("runner.py", "worker.py"):
        _same(sources.fingerprint((HERE / name).read_text(encoding="utf8").encode()), plan[name], name)
    return plan


def _cron(case, evidence):
    disk = evidence["disk"]
    _same(disk["jobs"], evidence["reopened"], "reopened records")
    _same([j["id"] for j in disk["jobs"]], ["digest", "inventory"], "job IDs")
    target, other = disk["jobs"]
    expected_peer = {
        "id": "inventory",
        "schedule": {"kind": "interval", "minutes": 120},
        "enabled": False,
        "state": "paused",
    }
    schedule = case["input"]["schedule"]
    last = datetime.fromisoformat(target["last_run_at"])
    if last.utcoffset() != timedelta():
        raise ValueError("unexpected job timezone")
    upcoming = target["next_run_at"]
    if schedule["kind"] == "interval":
        if not upcoming or datetime.fromisoformat(upcoming) - last != timedelta(
            minutes=schedule["minutes"]
        ):
            raise ValueError("incorrect interval after restart")
    else:
        _same(upcoming, None, "unschedulable time")
    error = target["last_error"]
    if schedule["kind"] == "cron" and not (isinstance(error, str) and "croniter" in error):
        raise ValueError("missing schedule error")
    if schedule["kind"] != "cron":
        _same(error, None, "normal run error")
    _same(target["repeat"]["times"], None, "repeat limit")
    _same(target["schedule"], schedule, "saved schedule")
    _same(other, expected_peer, "paused sibling")
    result = {
        "enabled": target["enabled"],
        "state": target["state"],
        "has_next_run": bool(upcoming),
        "has_error": bool(error),
        "last_status": target["last_status"],
        "completed": target["repeat"]["completed"],
        "schedule_intact": True,
        "other_intact": True,
    }
    _same(result, evidence["original"], "original and cold reads")
    return result


def _document(name, body):
    return f"---\nname: {name}\n---\n{body}\n"


def _skill(kind, case, evidence):
    for phase in ("start", "resolve", "repeat"):
        row = evidence[phase]
        expected_backup = phase == "start" and case["input"].get("backup", False)
        _same(row["backup_present"], expected_backup, "backup directory")
        entries = row["files"][".bundled_manifest"].splitlines()
        _same(
            sorted(line.partition(":")[0] for line in entries),
            row["result"]["manifest"],
            "disk manifest",
        )
    begin, end, repeat = (evidence[k] for k in ("start", "resolve", "repeat"))
    _same(end["files"], repeat["files"], "repeated sync")
    _same(repeat["result"], {**end["result"], "updated": []}, "repeated changes")
    initial = begin["result"]["manifest"]
    resumed = end["result"]
    before, after = (
        {k: v for k, v in entry["files"].items() if k != ".bundled_manifest"} for entry in (begin, end)
    )
    params = case["input"]
    wanted = case["expected"]
    changes = {"user_modified": resumed["user_modified"], "updated": resumed["updated"]}
    if kind == "backup":
        old = {"calendar/SKILL.md": _document("calendar", "Show today.")}
        if params["backup"]:
            text = "Keep my margin notes." if params["edited"] else "Keep the date."
            old["notes.bak/SKILL.md"] = _document("notes", text)
        _same(before, old, "staged backup")
        new = {"calendar/SKILL.md": _document("calendar", wanted["calendar"])}
        if wanted["installed"]:
            new["notes/SKILL.md"] = _document("notes", wanted["installed"])
        _same(after, new, "recovered skills")
        _same(initial, ["calendar", "notes"], "prior ownership")
        _same(resumed["manifest"], initial, "later ownership")
        return {
            **changes,
            "installed": after["notes/SKILL.md"].splitlines()[-1] if "notes/SKILL.md" in after else "",
            "backup_present": repeat["backup_present"],
            "calendar": after["calendar/SKILL.md"].splitlines()[-1],
            "repeat_updates": repeat["result"]["updated"],
        }
    notes, brief = "guides/notes/SKILL.md", "guides/brief/SKILL.md"
    _same(
        before,
        {
            notes: _document("notes", params["local_text"]),
            brief: _document("brief", "Summarize in one line."),
        },
        "initial skills",
    )
    _same(
        after,
        {
            notes: _document("notes", wanted["notes_text"]),
            brief: _document("brief", wanted["brief_text"]),
        },
        "updated skills",
    )
    return {
        **changes,
        "first_manifest": initial,
        "last_manifest": resumed["manifest"],
        "notes_text": after[notes].splitlines()[-1],
        "brief_text": after[brief].splitlines()[-1],
    }


def verify(report):
    """Rescore recorded observations against the original incident definitions."""
    try:
        _same(report["protocol"], MANIFEST, "recorded protocol")
        _same(report["revision"], REVISION, "recorded revision")
        _same(
            report["without_config"],
            {"file_written": False, "missing": "hermes_cli.config"},
            "missing module control",
        )
        results = {}
        for kind in KINDS:
            for case in catalog.read_incident("hermes-" + kind).cases:
                key = kind + "/" + case["id"]
                data = report["conditions"][key]
                result = _cron(case, data) if kind == "cron" else _skill(kind, case, data)
                _same(result, case["expected"], key)
                results[key] = result
        _same(sorted(results), sorted(report["conditions"]), "input coverage")
        return results
    except (AttributeError, KeyError, IndexError, TypeError, OverflowError) as error:
        raise ValueError("malformed Hermes observations") from error


def check():
    manifest()
    recorded = parse((STUDY / "observations.json").read_bytes())
    _same(hash_value(recorded), RECEIPT, "observations")
    return verify(recorded)
