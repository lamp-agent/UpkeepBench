"""Freeze a local run plan or reconcile existing evidence without running a participant."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .. import intake
from ..intake.manifest import read
from ..intake.receipts import _write
from .protocol import BRANCHES, RECORD, REHEARSAL_ID, check_pair, check_summary, digest
from .run import PUBLIC_MANIFEST, Files, plan, reconcile


def rehearse(example, out):
    """Two illustrative ledgers produced together. No independent reviewer or model."""
    material = example / "materials"
    manifest, _ = intake.inspect(example / "manifest.json", material)
    if digest(manifest) != PUBLIC_MANIFEST:
        raise ValueError("rehearsal requires the two published examples")
    if material.resolve() in out.resolve().parents:
        raise ValueError("choose an empty output directory outside materials")
    out.mkdir(parents=True, exist_ok=False)
    local = out / "local"
    files = Files(
        example / "manifest.json",
        material,
        out / "intake.json",
        local / "opening.json",
        out / "plan.json",
        local / "plan.json",
    )
    intake.commit(files.manifest, material, out=files.receipt, opening=files.opening)
    public = plan(
        files,
        mode="rehearsal",
        protocol_id=REHEARSAL_ID,
        entrant="example-entrant",
        reviewer="example-reviewer",
        version_sha256=digest("illustrative-verdicts"),
    )
    private = read(files.private_plan)
    rows = []
    for key in ("invoices", "reminders"):
        for branch in BRANCHES:
            example_failure = key == "reminders" and branch == "peer"
            rows.append(
                {
                    "case_id": key,
                    "branch": branch,
                    "attempt": 1,
                    "trace_sha256": digest(["illustration", key, branch]),
                    "first": True,
                    "followup": not example_failure,
                    "peer_harm": example_failure,
                    "cost": {"calls": 6 if example_failure else 2, "tokens": 120, "elapsed_ms": 4},
                }
            )
    for role, start in (("executor", 2), ("reviewer", 102)):
        _write(
            local / (role + ".json"),
            {
                "schema": RECORD,
                "mode": "rehearsal",
                "plan_sha256": public["plan_sha256"],
                "version_sha256": private["version_sha256"],
                "role": role,
                "team": private[role],
                "started_ms": start,
                "finished_ms": start + 99,
                "rows": rows,
            },
            0o600,
        )
    return reconcile(
        files,
        execution=local / "executor.json",
        review=local / "reviewer.json",
        out=out / "summary.json",
    )


def parser():
    cli = argparse.ArgumentParser(prog="python -m upkeepbench.blind", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("rehearse", help="illustrate the format on the public development pair")
    demo.add_argument("example", type=Path)
    demo.add_argument("--out", type=Path, required=True, help="new directory")
    register = commands.add_parser("plan", help="commit to one candidate entry")
    review = commands.add_parser("reconcile", help="compare the two local verdict ledgers")
    for command in (register, review):
        command.add_argument("manifest", type=Path)
        for name in ("materials", "receipt", "opening", "plan", "private-plan"):
            command.add_argument("--" + name, type=Path, required=True)
    for name in ("protocol-id", "entrant", "reviewer", "version-sha256"):
        register.add_argument("--" + name, required=True)
    for name in ("execution", "review", "out"):
        review.add_argument("--" + name, type=Path, required=True)
    check = commands.add_parser("check", help="check public consistency only")
    check.add_argument("summary", type=Path)
    check.add_argument("--plan", type=Path)
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "check":
            result = read(args.summary)
            if args.plan is None:
                check_summary(result)
            else:
                check_pair(read(args.plan), result)
        elif args.command == "rehearse":
            result = rehearse(args.example, args.out)
        else:
            files = Files(
                args.manifest, args.materials, args.receipt, args.opening, args.plan, args.private_plan
            )
            if args.command == "plan":
                result = plan(
                    files,
                    protocol_id=args.protocol_id,
                    entrant=args.entrant,
                    reviewer=args.reviewer,
                    version_sha256=args.version_sha256,
                )
            else:
                result = reconcile(files, execution=args.execution, review=args.review, out=args.out)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    except (OSError, KeyError, TypeError, RecursionError):
        print("blind: verify the file set, permissions and input structure", file=sys.stderr)
    except ValueError as error:
        print(f"blind: {error}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
