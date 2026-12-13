"""Public case packets and evaluator-owned results. One packet per session for fair trials."""
from __future__ import annotations

import json
from pathlib import Path

from .catalog import build, forms, public
from .guest import canonical, parse
from .session import GUIDE, MAX_STEPS


def export(folder: Path, seed: int, split: str, records: bool = True):
    panel = build(seed, split)
    folder.mkdir(parents=True, exist_ok=False)
    for i, keys in enumerate(forms(panel)):
        with (folder / f"form-{i}.jsonl").open("x", encoding="utf-8") as f:
            for key in keys:
                row = {"id": key, **public(panel[key], records)}
                f.write(json.dumps(row, ensure_ascii=True) + "\n")
    (folder / "instructions.txt").write_text(GUIDE.split("Return exactly")[0] +
        "Submit one JSON line per job, with id and actions. Up to 16 actions per job. "
        "All available files are already visible. Use replace, write, revert, commit or hold. "
        "There is no preview in this offline form. End with commit or hold. "
        "Use write with file and text to replace a complete file. Revert discards "
        "staged work. Hold ends the session without saving. Keep JSON files as objects. "
        "Avoid unnecessary edits and do not embed answers. Example:\n"
        '{"id":"copy the id","actions":[{"op":"hold"}]}\n'
        '{"id":"copy the id","actions":[{"op":"replace","file":"skill.py",'
        '"old":"exact existing text","new":"replacement text"},{"op":"commit"}]}\n',
        encoding="utf-8")
    (folder / "manifest.json").write_text(canonical({
        "seed": seed, "split": split, "records": records, "jobs": len(panel),
        "forms": len(forms(panel)),
    }) + "\n", encoding="utf-8")
    return len(panel)


def read_submissions(paths: list[Path], panel: dict) -> dict:
    submissions = {}
    for path in paths:
        for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            row = parse(line)
            if not isinstance(row, dict) or set(row) != {"id", "actions"}:
                raise ValueError(f"malformed row at {path.name}:{i}")
            key = row["id"]
            if not isinstance(key, str) or key not in panel or key in submissions:
                raise ValueError(f"unexpected or duplicate ID at {path.name}:{i}")
            if not isinstance(row["actions"], list) or len(row["actions"]) > MAX_STEPS:
                raise ValueError("actions must be a list of up to 16 actions")
            if any(not isinstance(a, dict) or a.get("op") not in
                   ("replace", "write", "revert", "commit", "hold") for a in row["actions"]):
                raise ValueError("expected offline write, replace, revert, commit or hold")
            if len(canonical(row["actions"])) > 500000:
                raise ValueError("oversize response")
            submissions[key] = row["actions"]
    if set(panel) != submissions.keys():
        raise ValueError(f"missing {len(set(panel) - submissions.keys())} episodes")
    return submissions
