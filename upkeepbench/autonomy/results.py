"""Verify a four-run local panel and measure paired changes by service."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from ..incidents.study import save
from ..lab.guest import canonical, parse
from ..memory.runner import digest
from . import pilot, prompts, study
from .worlds import CALIBRATION, CUES

SUBRUNS = {
    "all": ("all", False, 0),
    "repeat": ("calibration", False, 0),
    "reverse": ("calibration", True, 0),
    "rotate": ("calibration", False, 1),
}


def _decisions(row):
    return [[c["action"] for c in step["calls"]] for step in row["steps"]]


def _delta(pairs):
    counts = Counter(
        pairs=0,
        gains=0,
        losses=0,
        both=0,
        neither=0,
        action_changes=0,
        first_choice_changes=0,
    )
    for left, right in pairs:
        a, b = left["passed"], right["passed"]
        counts["pairs"] += 1
        counts["both"] += int(a and b)
        counts["neither"] += int(not a and not b)
        counts["gains"] += int(not a and b)
        counts["losses"] += int(a and not b)
        x, y = _decisions(left), _decisions(right)
        counts["action_changes"] += int(x != y)
        counts["first_choice_changes"] += int(x[0][0] != y[0][0])
    return dict(counts)


def comparison(left, right, *, cues=None):
    """Pair one fixed menu/rotation per run. Only explicitly selected dimensions may vary."""

    def index(rows, cue):
        result = {}
        for row in rows:
            service, history, _, notice, _ = row["case"].split("/")
            if cue is not None and cue != notice:
                continue
            key = (service, history, notice if cue is None else "")
            if key in result:
                raise ValueError("more than one trajectory per matched condition")
            result[key] = row
        return result

    a, b = cues or (None, None)
    before, after = index(left, a), index(right, b)
    if not before or before.keys() != after.keys():
        raise ValueError("service histories differ")
    pairs = [(row, after[key]) for key, row in before.items()]
    by_service = {
        name: _delta((row, after[k]) for k, row in before.items() if k[0] == name)
        for name in sorted({k[0] for k in before})
    }
    different = []
    identical = []
    for x, y in pairs:
        changed = any(
            first["observation"]["notice"] != second["observation"]["notice"]
            for first, second in zip(x["steps"], y["steps"], strict=True)
        )
        (different if changed else identical).append((x, y))
    rates = [(r["gains"] - r["losses"]) / r["pairs"] for r in by_service.values()]
    return {
        **_delta(pairs),
        "by_service": by_service,
        "net_range": [min(rates), max(rates)],
        **(
            {"cue_changed": _delta(different), "cue_unchanged": _delta(identical)}
            if cues
            else {}
        ),
    }


def _calibration(row):
    return row["case"].split("/")[0] in CALIBRATION


def summarize(doc):
    report = pilot.inspect(doc)
    rows = report["episodes"]
    usage = {key: Counter(dict.fromkeys(prompts.FIELDS, 0)) for key in CUES}
    replies = iter(doc["records"])
    for row in rows:
        for _ in range(row["metrics"]["calls"]):
            usage[row["case"].split("/")[3]].update(next(replies)["reply"]["usage"])
    return rows, {
        "identity": doc["identity"],
        "by_cue": report["summary"]["by_cue"],
        "usage": {k: dict(v) for k, v in usage.items()},
        "calls": len(doc["records"]),
        "raw_digest": doc["digest"],
    }


def analyze(records):
    if set(records) != set(SUBRUNS):
        raise ValueError("expected the main panel and three matched controls")
    main = records["all"]["identity"]
    ledgers = {}
    contrasts = {}
    for name, args in SUBRUNS.items():
        doc = records[name]
        if canonical(doc["design"]) != canonical(pilot.plan(*args)):
            raise ValueError(f"unexpected {name} protocol or selection")
        if doc["identity"]["weights_sha256"] != main["weights_sha256"]:
            raise ValueError("cannot mix models in a paired analysis")
        rows, metrics = summarize(doc)
        ledgers[name] = metrics
        if name == "all":
            base = [r for r in rows if _calibration(r)]
            extra = [r for r in rows if not _calibration(r)]
            metrics["calibration"] = study.summarize(base)["by_cue"]
            metrics["extension"] = study.summarize(extra)["by_cue"]
            metrics["contrasts"] = {
                a + "_to_" + b: comparison(rows, rows, cues=(a, b))
                for a, b in (
                    ("ordinary", "signal"),
                    ("ordinary", "explicit"),
                    ("signal", "explicit"),
                )
            }
        else:
            contrasts[name] = {
                "same_backend": doc["identity"] == main,
                **comparison(base, rows),
            }
    return {"protocol": pilot.protocol(), "runs": ledgers, "matched": contrasts}


def verify(folder: Path):
    """Public files are exactly the four separately collected runs."""
    files = {name: folder / f"{name}.json" for name in SUBRUNS}
    expected = {k: digest(path) for k, path in files.items()}
    data = analyze({k: parse(p.read_bytes()) for k, p in files.items()})
    if expected != {k: digest(path) for k, path in files.items()}:
        raise ValueError("input changed while reading the panel")
    return {"files": expected, **data}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, help="all.json, repeat.json, reverse.json and rotate.json"
    )
    dest = parser.add_mutually_exclusive_group()
    dest.add_argument("--out", type=Path, help="write the verified analysis")
    dest.add_argument(
        "--expect", type=Path, help="require agreement with this saved analysis"
    )
    args = parser.parse_args(argv)
    try:
        data = verify(args.folder)
        if args.expect and canonical(parse(args.expect.read_bytes())) != canonical(
            data
        ):
            raise ValueError("published results differ from this replay")
        if args.out:
            save(args.out, data)
        main = data["runs"]["all"]
        print(
            f"Verified {main['identity']['weights_sha256']} over {main['calls']} main calls"
        )
        for key in CUES:
            row = main["by_cue"][key]
            print(
                f"{key}: {row['passed']}/{row['episodes']} complete paths, "
                f"{row['drift_corrected']}/{row['drift']} drift repairs"
            )
        for name, result in data["matched"].items():
            label = "same backend" if result["same_backend"] else "backend changed"
            print(
                f"{name} ({label}): +{result['gains']} -{result['losses']}, "
                f"{result['action_changes']}/{result['pairs']} different decisions"
            )
    except (
        StopIteration,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        RecursionError,
        IndexError,
    ) as exc:
        print(f"service results: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
