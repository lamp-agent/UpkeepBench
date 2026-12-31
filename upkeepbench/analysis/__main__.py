"""Summarize the published wording studies offline."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .report import markdown
from .wording import study_report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m upkeepbench.analysis", description=__doc__)
    parser.add_argument("study", choices=("variation", "cross"))
    parser.add_argument("--csv", type=Path, help="check and summarize a complete public CSV export")
    parser.add_argument(
        "--format", choices=("json", "md"), help="default to Markdown or infer from .json"
    )
    parser.add_argument("--out", type=Path, help="write to a new file instead of standard output")
    args = parser.parse_args(argv)
    try:
        if args.out and args.out.exists():
            raise FileExistsError(f"output already exists at {args.out}")
        doc = study_report(args.study, csv_path=args.csv)
        fmt = args.format or ("json" if args.out and args.out.suffix.lower() == ".json" else "md")
        if fmt == "json":
            text = json.dumps(doc, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n"
        else:
            text = markdown(doc)
        if args.out is None:
            sys.stdout.write(text)
        else:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf8", newline="\n") as stream:
                stream.write(text)
        return 0
    except (ValueError, RuntimeError, OSError, csv.Error) as err:
        print("analysis:", err, file=sys.stderr)
        return 2
    except (KeyError, IndexError, TypeError, AttributeError, RecursionError):
        print("analysis: malformed record", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
