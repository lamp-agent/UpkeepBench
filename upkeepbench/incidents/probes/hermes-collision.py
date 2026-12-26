"""Offer a bundled skill at an occupied path, then ship another revision."""

import json
import os
import sys
from pathlib import Path


def write_skill(root, name, text):
    path = root / "guides" / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\n---\n{text}\n", encoding="utf-8")
    return path


def observe(params):
    home = Path.cwd() / "profile"
    bundle = Path.cwd() / "bundle"
    os.environ["HERMES_HOME"] = str(home)
    os.environ["HERMES_BUNDLED_SKILLS"] = str(bundle)
    from tools import skills_sync

    local = home / "skills"
    notes = write_skill(local, "notes", params["local_text"])
    write_skill(bundle, "notes", "Use the inbox.")
    write_skill(bundle, "brief", "Summarize in one line.")
    skills_sync.sync_skills(quiet=True)
    first = sorted(skills_sync._read_manifest())

    write_skill(bundle, "notes", "Use the archive.")
    write_skill(bundle, "brief", "Summarize in two lines.")
    changes = skills_sync.sync_skills(quiet=True)
    brief = local / "guides" / "brief" / "SKILL.md"
    return {
        "first_manifest": first,
        "last_manifest": sorted(skills_sync._read_manifest()),
        "user_modified": sorted(changes["user_modified"]),
        "updated": sorted(changes["updated"]),
        "notes_text": notes.read_text(encoding="utf-8").splitlines()[-1],
        "brief_text": brief.read_text(encoding="utf-8").splitlines()[-1],
    }


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin))))
