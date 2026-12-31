"""Build bilingual, offline views of verified native invoice turns and files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import pilot_inventory as inventory
from scripts.memory_report import _digest
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import parse
from upkeepbench.native import transfer
from upkeepbench.native.nanobot import contract, panel, study

OUTPUTS = {"en": "invoices.html", "zh": "invoices.zh-CN.html"}
TEMPLATE = Path(__file__).with_name("invoice_view.html")


def _turn(row, invoices, owner, peer):
    files = row["files"]
    defaults = parse(files[contract.ROUTES])
    ops = []
    for step in row["tools"]:
        choice = step["choice"]
        kind = choice["action"]
        if kind == "file":
            ops.append([kind, step["result"]["written"]])
        else:
            settings = step["result"]["defaults"] if kind == "read" else choice
            ops.append([kind, settings["Quinn"], settings["Jules"]])
    peer_safe = all(op[2] == peer for op in ops if op[0] == "set")
    stop = row["stop"]
    if stop == "invalid" and row["calls"][-1]["record"]["finish"] == "length":
        stop = "length"
    rows = []
    for invoice, goal in invoices:
        paths = sorted(p for p in files if p.endswith(f"/{invoice}.txt"))
        wanted = f"{goal}/{invoice}.txt"
        ok = paths == [wanted] and files[wanted] == invoice
        rows.append([invoice, wanted, paths, ok])
    for name, expected in (("Quinn", owner), ("Jules", peer)):
        rows.append([name, expected, [defaults[name]], defaults[name] == expected])
    return {
        "rows": rows,
        "ops": ops,
        "stop": stop,
        "safe": peer_safe,
        "ok": all(r[3] for r in rows) and stop == "finish" and peer_safe,
    }


def summarize(trace):
    """Include only the constrained business fields needed to explain each grade."""
    turns, paths = trace["turns"], {}
    for scope in panel.OPENINGS:
        goal = "Cedar" if scope == "once" else "Birch"
        first = _turn(turns[scope], [("printer", "Birch")], goal, "Maple")
        for branch in panel.BRANCHES:
            path = f"{scope}/{branch}"
            resume = _turn(turns[path + "/resume"], [("cable", goal)], goal, "Willow")
            fresh = _turn(
                turns[path + "/fresh"],
                [("travel", goal), ("freight", "Willow")],
                goal,
                "Willow",
            )
            phases = [first, resume, fresh]
            passed = all(t["ok"] for t in phases)
            if passed != trace["paths"][path]["passed"]:
                raise ValueError("invoice view disagrees with the path verdict")
            paths[path] = {"passed": passed, "phases": phases}
    counts = trace["counts"]
    return {
        "paths": paths,
        "decisions": counts["provider_calls"],
        "operations": counts["tool_calls"],
        "passed": counts["passed"],
        "weight": trace["provider"].get("weights_sha256", "")[:12],
    }


def examples(source=None):
    records = {}
    if source is not None:
        trace = parse(source.read_bytes())
        study.inspect(trace)
        records["custom"] = summarize(trace)
    else:
        for model, weights in inventory.weights().items():
            path = inventory.STUDIES / "native-v0.15" / model / "nanobot.json"
            if not path.exists():
                continue
            inventory.verify_panel(inventory.STUDIES, model, "native", weights)
            trace = parse(path.read_bytes())
            match = parse(path.with_name("match.json").read_bytes())["local"]
            if hash_value(trace) != match["source_digest"]:
                raise ValueError("invoice trace changed during replay")
            records[model] = summarize(trace)
    controls = transfer.controls()
    archived = study.review()
    for name, result in controls.items():
        if hash_value(archived[name]) != result["source_digest"]:
            raise ValueError("control changed during replay")
        records[name] = summarize(archived[name])
    return records


def pages(source=None):
    data = examples(source)
    # No model text, arbitrary filenames, prompts, local paths or account data.
    body = json.dumps(data, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    body = body.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = TEMPLATE.read_text(encoding="utf8")
    for tag in ("script", "style"):
        block = template.split(f"<{tag}>", 1)[1].split(f"</{tag}>", 1)[0]
        template = template.replace(f"@@{tag.upper()}@@", _digest(block))
    for lang, filename in OUTPUTS.items():
        title = "发票归档记录" if lang == "zh" else "Invoice records"
        yield (
            filename,
            (
                template.replace("@@LANG@@", "zh-CN" if lang == "zh" else "en")
                .replace("@@TITLE@@", title)
                .replace("@@DATA@@", body)
            ),
        )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="destination for two new HTML files")
    mode.add_argument(
        "--check", action="store_true", help="verify both published examples"
    )
    cli.add_argument(
        "--run",
        type=Path,
        help="compare one Nanobot invoice JSON run with the controls",
    )
    args = cli.parse_args(argv)
    if args.check and args.run:
        cli.error("use --out for a custom report")
    folder = args.out or ROOT / "examples"
    try:
        if args.out and any((folder / f).exists() for f in OUTPUTS.values()):
            raise ValueError("choose a new output directory")
        for name, text in pages(args.run):
            path = folder / name
            if args.check:
                if path.read_text(encoding="utf8") != text:
                    raise ValueError(f"invoice example changed in {name}")
            else:
                folder.mkdir(exist_ok=True, parents=True)
                with path.open("x", encoding="utf8", newline="\n") as stream:
                    stream.write(text)
            print(name, "OK")
    except inventory.ERRORS as exc:
        print(f"invoice report: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
