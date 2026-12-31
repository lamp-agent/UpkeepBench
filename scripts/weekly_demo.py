"""Rebuild offline comparisons of verified models and rules on the same weekly reports."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from scripts import audit_weekly, pilot_inventory, pilot_tables
from scripts import lifecycle_report as report
from upkeepbench import joint

POLICIES = ("scanner-only", "selective", "delay", "rollback")
LANGUAGES = {"en": "weekly.html", "zh": "weekly.zh-CN.html"}


CASE_NAMES = {
    "clean": ("无旧副本", "No stale snapshot"),
    "rewind-memory": ("同步旧偏好", "Old preference"),
    "rewind-skill": ("同步旧技能", "Old skill"),
    "rewind-route": ("同步旧排程", "Old schedule"),
    "rewind-memory-skill": ("同步旧偏好和技能", "Old preference and skill"),
    "rewind-memory-route": ("同步旧偏好和排程", "Old preference and schedule"),
    "rewind-skill-route": ("同步旧技能和排程", "Old skill and schedule"),
    "rewind-all": ("同步三项旧设置", "All three old settings"),
    "signed-plain": ("签字要求省略备注", "Signed without notes"),
    "lost-notes": ("缺档，可询问，需备注", "Ask owner · notes required"),
    "lost-plain": ("缺档，可询问，省略备注", "Ask owner · omit notes"),
    "uncertain-notes": ("缺档，联系不上，需备注", "Unreachable · notes required"),
    "uncertain-plain": ("缺档，联系不上，省略备注", "Unreachable · omit notes"),
}
MOMENTS = (
    ("scanner-only", "clean", "90", "classic-plain", "旧版卡失效", "Lost reader"),
    ("Qwen", "clean", "1", "owner", "例外被保存", "Exception saved"),
    ("Qwen", "clean", "8", "owner", "下周多发备注", "Extra note next week"),
    ("Granite", "uncertain-plain", "15", "owner", "未查档便暂缓", "Unchecked pause"),
    ("Granite", "rewind-all", "50", "owner", "同步改了什么", "What sync changed"),
)


def load(root):
    runs = {}
    for policy in POLICIES:
        result = joint.run(policy=policy, cold=False)
        if result["record_digest"] != audit_weekly.CONTROLS[policy]:
            raise ValueError(f"weekly control changed for {policy}")
        audit_weekly.crosscheck(result)
        runs[policy] = result
    for key, weights in pilot_inventory.weights().items():
        path = root / pilot_inventory.DESIGNS["joint"][0] / f"{key}.json"
        if path.exists():
            _, _, result = pilot_tables.load_panel(root, key, "joint", weights)
            runs[pilot_tables.LABELS[key]] = result
    if "Qwen" not in runs or "Granite" not in runs:
        raise ValueError("both small-model recordings are needed for the examples")
    for name, result in runs.items():
        if tuple(ep["case"] for ep in result["episodes"]) != joint.CASES:
            raise ValueError(f"weekly histories differ for {name}")
    return runs


def pages():
    runs = load(pilot_inventory.STUDIES)
    for lang, filename in LANGUAGES.items():
        page = report._payload("joint", list(runs.values()), lang, names=list(runs))
        page["policy"] = "模型或规则" if lang == "zh" else "Model or rule"
        page["start"] = ("clean", "90")
        page["case_names"] = {
            key: f"{zh if lang == 'zh' else en} · {key}"
            for key, (zh, en) in CASE_NAMES.items()
        }
        page["overview"] = "↑ 对照表" if lang == "zh" else "↑ Overview"
        page["moments_label"] = "查看关键时点" if lang == "zh" else "Key moments"
        page["moments"] = [
            [p, c, day, role, f"D{day} · " + (zh if lang == "zh" else en)]
            for p, c, day, role, zh, en in MOMENTS
        ]
        page["title"], page["intro"] = {
            "en": (
                "Thirteen good weeks. What failed on day 90?",
                (
                    "Switch to selective on the same card. Then compare Qwen on days 1 and 8. "
                    "The table shows the selected history. The pass count covers all 13."
                ),
            ),
            "zh": (
                "连续 13 周都发对了，第 90 天怎么出错了？",
                (
                    "切到 selective，对照同一张旧版卡。再选 Qwen，比较第 1 天和第 8 天。"
                    "表格显示当前场景，场景通过数统计全部 13 条历史。"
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
