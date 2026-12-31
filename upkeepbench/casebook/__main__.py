"""Inspect the public source index from the repository root."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..incidents.study import save
from . import INDEX, audit


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(dest="command", required=True)
    verify = tasks.add_parser("audit", help="reconcile an index with the public records")
    verify.add_argument("--index", type=Path, default=INDEX)
    export = tasks.add_parser("export", help="save a fresh checked copy to a new file")
    export.add_argument("--out", type=Path, required=True)
    inspect = tasks.add_parser("show", help="inspect one change, release pair or format")
    inspect.add_argument("name", help="e.g. nano-memory, sheets or books")
    args = parser.parse_args(argv)
    try:
        doc = audit(getattr(args, "index", INDEX))
        if args.command == "export":
            save(args.out, doc)
            print(f"Wrote {args.out}")
            return
        if args.command == "show":
            for group in doc["counts"]:
                if args.name in doc[group]:
                    record = {
                        "name": args.name,
                        "applies_to_all_entries": doc["applies_to_all_entries"],
                        "evidence_type": doc["evidence_types"][group],
                        group: doc[group][args.name],
                    }
                    print(json.dumps(record, sort_keys=True, indent=2))
                    return
            raise ValueError(f"unknown case name {args.name!r}")

        totals = doc["counts"]
        c = totals["component_changes"]
        overlap = c["supplement_overlap"]
        print(f"Verified {c['changes']} public changes in {c['projects']} projects.")
        print(
            f"{c['fault_inputs']} fault inputs + {c['control_inputs']} controls, "
            f"{c['historical_records']} historical records."
        )
        print(
            f"Later component checks cover {c['inputs_with_later_evidence']} inputs. "
            f"Supplementary checks covered {overlap['previously_incomplete']} gaps "
            f"and repeated {overlap['repeat']} inputs."
        )
        print(
            f"The index also covers {totals['package_version_pairs']} package version pairs and "
            f"{totals['standards_based_fixtures']} standards-based fixtures."
        )
        print("Public development material only. Real user outcomes and independence are unmeasured.")
    except (OSError, KeyError, IndexError, TypeError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
