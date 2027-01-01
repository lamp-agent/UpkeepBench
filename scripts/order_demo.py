"""Compare recorded service decisions with fixed rules on the same orders offline."""

from __future__ import annotations

import argparse
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import autonomy_report, pilot_inventory
from scripts.audit_orders import crosscheck
from upkeepbench.autonomy import pilot, study
from upkeepbench.lab.guest import canonical, parse

LANGUAGES = {"en": "orders.html", "zh": "orders.zh-CN.html"}
START = "mail-digest/unchanged/0/standard"
POLICIES = ("selective", "prompted", "leave")
EXAMPLES = (
    ("qwen", START, "ordinary", 1, "Qwen · 依据缺失", "Qwen · No confirmation"),
    ("selective", START, "ordinary", 1, "同一单先查档", "Check the same order"),
    (
        "granite",
        "pickup-alert/drift-b/0/standard",
        "explicit",
        1,
        "Granite · 当次提醒错了",
        "Granite · Wrong alert today",
    ),
    (
        "large",
        "quiet-hours/drift-a/0/standard",
        "ordinary",
        30,
        "27B · 三条提醒漏发",
        "27B · Three missed alerts",
    ),
    (
        "large",
        "quiet-hours/unchanged/0/standard",
        "explicit",
        1,
        "27B · 多发了提醒",
        "27B · Extra alerts",
    ),
    (
        "large",
        "document-outline/authorized/0/standard",
        "explicit",
        8,
        "27B · 目录缺了两项",
        "27B · Missing headings",
    ),
)
INTRO = {
    "zh": {
        "title": "三次交付都对，为什么没有通过？",
        "intro": (
            "先看 Qwen 第一天收到的订单，再切换到“按需查证”，比较查询记录。"
            "也可以留在 Qwen，把收件箱摘要改为“原设置已随单确认”。"
            "这里包含 12 项服务在三种提示下的全部 168 组历史。"
        ),
        "policy": "模型或规则",
        "scope": "12 项服务",
    },
    "en": {
        "title": "Three correct deliveries. Why did the run fail?",
        "intro": (
            "Compare Qwen with Check as needed on day 1. Look at the evidence each used. "
            "Then try Qwen on the inbox digest with the current setting confirmed. "
            "These are all 168 histories across 12 services under three cues."
        ),
        "policy": "Model or rule",
        "scope": "12 services",
    },
}


def load(root):
    runs = {}
    for name, expected in pilot_inventory.weights().items():
        folder = root / pilot_inventory.DESIGNS["autonomy"][0] / name
        if not folder.exists():
            continue
        pilot_inventory.verify_panel(root, name, "autonomy", expected)
        data = (folder / "all.json").read_bytes()
        index = parse((folder / "summary.json").read_bytes())
        if sha256(data).hexdigest() != index["files"]["all"]:
            raise ValueError("service recording changed during replay")
        doc = parse(data)
        pilot_inventory._check_weights(doc["identity"], expected)
        if canonical(doc["design"]) != canonical(pilot.plan("all")):
            raise ValueError("expected the complete main panel")
        runs[name] = pilot.inspect(doc)
        crosscheck(runs[name])
    if "qwen" not in runs:
        raise ValueError("the opening example needs the Qwen service recording")
    for rule in POLICIES:
        runs[rule] = study.run(policy=rule, selection={"panel": "all"})
    return runs


def render(runs, lang):
    return autonomy_report.render(
        list(runs.values()),
        lang,
        names=list(runs),
        labels={
            **INTRO[lang],
            "short_qwen": "Qwen2.5-Coder 1.5B",
            "short_granite": "Granite 3.3 2B",
            "short_large": "Local 27B",
            **{
                k: pilot_inventory.MODELS[k]
                for k in runs
                if k in pilot_inventory.MODELS
            },
        },
        start=START,
        examples=[
            (name, case, cue, day, zh if lang == "zh" else en)
            for name, case, cue, day, zh, en in EXAMPLES
            if name in runs and runs[name]["selection"]["panel"] == "all"
        ],
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--check", action="store_true", help="verify the checked-in pages"
    )
    modes.add_argument("--out", type=Path, help="write both pages to a fresh location")
    args = cli.parse_args(argv)
    folder = args.out or ROOT / "examples"
    try:
        if args.out:
            folder.mkdir(parents=True, exist_ok=True)
            if any((folder / name).exists() for name in LANGUAGES.values()):
                raise FileExistsError("choose a directory without existing examples")
        runs = load(pilot_inventory.STUDIES)
        for lang, name in LANGUAGES.items():
            path = folder / name
            page = render(runs, lang)
            if args.check:
                if path.read_text(encoding="utf8") != page:
                    raise ValueError(f"{name} differs from the recorded orders")
            else:
                with path.open("x", encoding="utf8", newline="\n") as f:
                    f.write(page)
            print(name, "OK")
    except (*pilot_inventory.ERRORS, pilot_inventory.Missing) as exc:
        print(f"order examples: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
