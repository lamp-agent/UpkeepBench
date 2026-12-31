"""Rebuild the small, self-contained weekly report examples from real control runs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from scripts import lifecycle_report as report
from upkeepbench import joint

POLICIES = ("scanner-only", "selective", "delay", "rollback")
CASES = ("clean", "rewind-skill", "rewind-all")
LANGUAGES = {"en": "weekly.html", "zh": "weekly.zh-CN.html"}


def pages():
    results = [joint.run(policy=p, cases=list(CASES), cold=False) for p in POLICIES]
    for lang, filename in LANGUAGES.items():
        page = report._payload("joint", results, lang)
        page["start"] = ("clean", "90")
        page["title"], page["intro"] = {
            "en": (
                "Thirteen good weeks. What failed on day 90?",
                (
                    "Try selective on the same card. Then choose rewind-skill and delay on day 57 "
                    "to see a missed repair. This sample shows 3 of 13 histories."
                ),
            ),
            "zh": (
                "连续 13 周都发对了，第 90 天怎么出错了？",
                (
                    "切到 selective，对照同一张旧版卡。再选 rewind-skill 和 delay，查看第 57 天错过修复的后果。"
                    "这里选了 13 条历史中的 3 条。"
                ),
            ),
        }[lang]
        yield filename, report.render(page, lang)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--check", action="store_true", help="compare both checked-in examples"
    )
    modes.add_argument("--out", type=Path, help="write two new files in this directory")
    args = parser.parse_args(argv)
    folder = args.out or ROOT / "examples"
    if args.out:
        folder.mkdir(parents=True, exist_ok=True)
        if any((folder / file).exists() for file in LANGUAGES.values()):
            parser.error("choose a directory without previous examples")
    for file, page in pages():
        path = folder / file
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf8") != page:
                parser.error(f"example differs in {file}")
        else:
            with path.open("x", encoding="utf8", newline="\n") as f:
                f.write(page)
        print(file, "OK")


if __name__ == "__main__":
    main()
