"""Resume sync with either a stranded skill backup or an intentional removal."""

import json
import os
import sys
from pathlib import Path
from types import ModuleType


def write_skill(directory, text):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(f"---\nname: {directory.name}\n---\n{text}\n", encoding="utf-8")


def observe(params):
    home = Path.cwd() / "profile"
    bundle = Path.cwd() / "bundle"
    os.environ["HERMES_HOME"] = str(home)
    os.environ["HERMES_BUNDLED_SKILLS"] = str(bundle)
    sys.modules["yaml"] = ModuleType("yaml")
    from tools import skills_sync

    write_skill(bundle / "notes", "Keep the date.")
    write_skill(bundle / "calendar", "Show today.")
    skills_sync.sync_skills(quiet=True)

    notes = home / "skills" / "notes"
    backup = notes.with_suffix(".bak")
    if params["edited"]:
        write_skill(notes, "Keep my margin notes.")
    notes.rename(backup if params["backup"] else Path.cwd() / "removed")
    write_skill(bundle / "notes", "Keep the date and title.")
    write_skill(bundle / "calendar", "Show the full week.")

    changes = skills_sync.sync_skills(quiet=True)
    repeat = skills_sync.sync_skills(quiet=True)
    document = notes / "SKILL.md"
    calendar = home / "skills" / "calendar" / "SKILL.md"
    return {
        "installed": document.read_text(encoding="utf-8").splitlines()[-1] if document.exists() else "",
        "backup_present": backup.exists(),
        "user_modified": sorted(changes["user_modified"]),
        "updated": sorted(changes["updated"]),
        "calendar": calendar.read_text(encoding="utf-8").splitlines()[-1],
        "repeat_updates": sorted(repeat["updated"]),
    }


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin))))
