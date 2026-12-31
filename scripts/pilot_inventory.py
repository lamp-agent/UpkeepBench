"""Replay available local pilot evidence against the three frozen study designs, offline."""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import audit_invoices
from upkeepbench.autonomy import pilot as autonomy
from upkeepbench.autonomy import results
from upkeepbench.joint import pilot as joint
from upkeepbench.lab.guest import canonical, parse

STUDIES = Path(__file__).resolve().parents[1] / "studies"
MODELS = {
    "qwen": "Qwen2.5-Coder 1.5B Instruct Q4_K_M",
    "granite": "Granite 3.3 2B Instruct Q4_K_M",
    "large": "Local 27B GGUF",
}
# SHA-256 of the committed DESIGN.md text with LF line endings.
DESIGNS = {
    "native": ("native-v0.15", "3c632ff0b5fd44d04667fd9d84a6ccb53fcca93c276f2012b4aa8e7da79880d1"),
    "autonomy": (
        "autonomy-v0.16",
        "b7eed280bc38842753f1036e3df2159b19144f5fa97d64d69a9b3bbc61bada9e",
    ),
    "joint": ("joint-v0.20", "8f6664533b847bebdf3423062f4c8e71eee333c31b7ca43062e831b6538af54a"),
}
FILES = {
    "native": ("nanobot", "agents_sdk", "openclaw", "hermes", "match"),
    "autonomy": ("all", "repeat", "reverse", "rotate", "summary"),
}
PANELS = tuple(f"{model}/{study}" for model in MODELS for study in DESIGNS)
ERRORS = (
    ValueError,
    OSError,
    RuntimeError,
    KeyError,
    TypeError,
    IndexError,
    AttributeError,
    OverflowError,
    StopIteration,
    sqlite3.Error,
)


class Missing(Exception):
    """An absent file set or a verified subset of the planned histories."""


def weights(designs=STUDIES):
    """Use the checkout's designs even when the data lives in a staging directory."""
    texts = {}
    for study, (folder, digest) in DESIGNS.items():
        text = (designs / folder / "DESIGN.md").read_text(encoding="utf8")
        if sha256(text.encode("utf8")).hexdigest() != digest:
            raise ValueError(f"{folder}/DESIGN.md differs from the frozen design")
        texts[study] = text
    rows = r"^\| (.+?) \| `([0-9a-f]{64})` \|$"
    labels = dict(re.findall(rows, texts["native"], re.MULTILINE))
    if labels != dict(re.findall(rows, texts["joint"], re.MULTILINE)):
        raise ValueError("native and joint weights differ")
    if (
        "../native-v0.15/DESIGN.md" not in texts["autonomy"]
        or autonomy.protocol() not in texts["autonomy"]
    ):
        raise ValueError("autonomy protocol differs from the frozen design")
    if (
        joint.protocol() not in texts["joint"]
        or joint.study.protocol_digest() not in texts["joint"]
    ):
        raise ValueError("weekly service or pilot differs from the frozen design")
    return {model: labels[label] for model, label in MODELS.items()}


def _check_weights(identity, expected):
    if identity["weights_sha256"] != expected:
        raise ValueError("recorded weights SHA-256 differs from the assigned model")


def _match(path, actual):
    if canonical(parse(path.read_bytes())) != canonical(actual):
        raise ValueError(f"{path.name} differs from the replay")


def verify_panel(root, model, study, expected):
    folder = root / DESIGNS[study][0]
    if study == "joint":
        path = folder / f"{model}.json"
        if not path.is_file():
            raise Missing(path.name)
        doc = parse(path.read_bytes())
        _check_weights(doc["identity"], expected)
        report = joint.inspect(doc)
        plan = joint.plan()
        # The underlying collector permits legitimate exploratory subsets.
        if (
            canonical(doc["design"]) != canonical(plan)
            or len(report["episodes"]) != plan["episodes"]
        ):
            raise Missing(f"only {len(report['episodes'])}/{plan['episodes']} weekly histories")
        return f"{len(report['episodes'])} weekly histories"

    folder /= model
    absent = [f"{name}.json" for name in FILES[study] if not (folder / f"{name}.json").is_file()]
    if absent:
        total = len(FILES[study])
        raise Missing(", ".join(absent) + f" ({total - len(absent)}/{total} files present)")
    if study == "native":
        matched, _ = audit_invoices.read(folder)
        if matched["provider"]["name"] != "local":
            raise ValueError("expected a local model, received a scripted control")
        _check_weights(matched["provider"], expected)
        # The native CLI wraps the alignment under the provider name.
        _match(folder / "match.json", {"local": matched})
        paths, runners = len(matched["paths"]), len(matched["runner_evidence"])
        if paths != 4 or runners != 4:
            raise Missing(f"{paths}/4 invoice paths across {runners}/4 runners")
        return f"{paths} invoice paths across {runners} runners"

    verified = results.verify(folder)
    sizes = {}
    for key in results.SUBRUNS:
        run = verified["runs"][key]
        _check_weights(run["identity"], expected)
        sizes[key] = sum(row["episodes"] for row in run["by_cue"].values())
    _match(folder / "summary.json", verified)
    if sizes != {"all": 504, "repeat": 126, "reverse": 126, "rotate": 126}:
        raise Missing(f"expected 504 main and 126 histories per control, found {sizes}")
    repeat = verified["matched"]["repeat"]["same_backend"]
    return f"{sizes['all']} main histories and 3 paired controls, " + (
        "same backend repeat" if repeat else "repeat backend changed"
    )


def main(argv=None):
    cli = argparse.ArgumentParser(
        description=__doc__,
        epilog="Exit 0 for verified available panels, 1 for missing required panels, 2 for invalid evidence.",
        allow_abbrev=False,
    )
    cli.add_argument(
        "--root",
        type=Path,
        default=STUDIES,
        help="directory containing native-v0.15, autonomy-v0.16 and joint-v0.20 (default: studies)",
    )
    cli.add_argument(
        "--require",
        action="extend",
        nargs="+",
        default=[],
        choices=[*MODELS, *PANELS],
        metavar="MODEL[/STUDY]",
        help="require qwen, granite or large, optionally limited to /native, /autonomy or /joint. Repeatable.",
    )
    args = cli.parse_args(argv)
    try:
        if args.root.exists() and not args.root.is_dir():
            raise ValueError("expected an evidence directory")
        assigned = weights()
    except ERRORS as exc:
        print(f"Pilot inventory error: {exc}", file=sys.stderr)
        return 2

    required = {p for p in PANELS if p in args.require or p.split("/")[0] in args.require}
    verified = set()
    invalid = set()
    for model, expected in assigned.items():
        print(f"{model}  expected weights SHA-256 {expected}")
        for study in DESIGNS:
            key = f"{model}/{study}"
            try:
                details = verify_panel(args.root, model, study, expected)
            except Missing as exc:
                print(f"  {key}  missing  {exc}")
            except ERRORS as exc:
                invalid.add(key)
                print(f"  {key}  invalid  {exc}")
            else:
                verified.add(key)
                print(f"  {key}  verified  {details}")
    absent = sorted(required - verified - invalid)
    missing = len(PANELS) - len(verified) - len(invalid)
    print(
        f"Verified {len(verified)}/{len(PANELS)} panels. Missing {missing}. Invalid {len(invalid)}."
    )
    if verified == set(PANELS):
        print("All three local pilot suites are complete.")
    if absent:
        print("Missing required panels: " + ", ".join(absent), file=sys.stderr)
    return 2 if invalid else int(bool(absent))


if __name__ == "__main__":
    raise SystemExit(main())
