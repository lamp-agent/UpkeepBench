"""Run one step of the fixed Hermes component checks in a private interpreter."""

from __future__ import annotations

import importlib.util
import json
import os
import runpy
import sys
from pathlib import Path
from types import ModuleType


def restrict():
    """Defense in depth for the reviewed source revision. No site packages or external services."""
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        raise RuntimeError("an isolated worker is required")
    work = Path.cwd().resolve()
    if (
        Path.home().resolve() != work / "home"
        or Path(os.environ["HERMES_HOME"]).resolve() != work / "profile"
    ):
        raise RuntimeError("expected an isolated home")
    packages = (work.parent, Path(sys.base_prefix).resolve())

    def audit(event, args):
        if event.startswith(
            (
                "socket.",
                "subprocess.",
                "os.exec",
                "os.spawn",
                "os.posix_spawn",
                "os.system",
                "os.startfile",
            )
        ):
            raise PermissionError("network and child processes disabled")
        if event == "open" and not isinstance(args[0], int):
            target = Path(os.path.abspath(os.fsdecode(args[0])))
            write = args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)
            if not any(target.is_relative_to(root) for root in ((work,) if write else packages)):
                raise PermissionError("unexpected file access")

    sys.addaudithook(audit)
    sys.path.insert(0, str(work.parent / "src"))
    sys.modules["hermes_yaml"] = ModuleType("hermes_yaml")


def cron(probe, phase, args):
    if importlib.util.find_spec("croniter") is not None:
        raise RuntimeError("this workload requires croniter to be absent")
    if phase == "omit":
        try:
            probe["observe"](args)
        except ModuleNotFoundError as exc:
            if exc.name != "hermes_cli.config":
                raise
            return {"missing": exc.name, "file_written": Path("profile/cron/jobs.json").exists()}
        raise RuntimeError("the missing configuration control unexpectedly ran")
    if phase == "mark":
        return probe["observe"](args)
    from cron import jobs

    return jobs.load_jobs()


def skills(probe, phase, args):
    catalog = ModuleType("hermes_cli.skill_catalog")
    catalog.provenance = ModuleType("hermes_cli.skill_catalog.provenance")
    sys.modules[catalog.__name__] = catalog
    from tools import skills_sync

    if phase == "start":
        write = probe["write_skill"]
        bundle = Path.cwd() / "bundle"
        local = Path.cwd() / "profile" / "skills"
        if "backup" in args:
            write(bundle / "notes", "Keep the date.")
            write(bundle / "calendar", "Show today.")
        else:
            write(local, "notes", args["local_text"])
            write(bundle, "notes", "Use the inbox.")
            write(bundle, "brief", "Summarize in one line.")
        skills_sync.sync_skills(quiet=True)
        if "backup" in args:
            notes = local / "notes"
            if args["edited"]:
                write(notes, "Keep my margin notes.")
            notes.rename(local / "notes.bak" if args["backup"] else Path.cwd() / "removed")
            write(bundle / "notes", "Keep the date and title.")
            write(bundle / "calendar", "Show the full week.")
        else:
            write(bundle, "notes", "Use the archive.")
            write(bundle, "brief", "Summarize in two lines.")
        return {"manifest": sorted(skills_sync._read_manifest())}
    changes = skills_sync.sync_skills(quiet=True)
    return {
        "manifest": sorted(skills_sync._read_manifest()),
        "user_modified": sorted(changes["user_modified"]),
        "updated": sorted(changes["updated"]),
    }


if __name__ == "__main__":
    restrict()
    request = json.load(sys.stdin)
    legacy = runpy.run_path(str(Path.cwd().parent / "probe.py"))
    step = cron if request["kind"] == "cron" else skills
    result = step(legacy, request["phase"], request["input"])
    print(json.dumps(result))
