"""A small, self-contained view of replayed evidence. Preserve each study's units."""

from __future__ import annotations

from html import escape
from json import dumps

COUNTERS = {
    "autonomy": (
        ("new_damage", "Healthy fields damaged", "新损坏的正常字段"),
        ("unsupported", "Unsupported decisions", "缺少依据的决策"),
        ("read", "Records checked", "查阅记录次数"),
        ("asked", "Questions", "询问次数"),
    ),
    "followup": (
        ("lost_jobs", "Jobs lost", "损失的任务"),
        ("gained_jobs", "Jobs gained", "挽回的任务"),
        ("peer_damaged", "Pairs with peer damage", "影响他人的配对"),
        ("recurrence", "Recurrences", "复发次数"),
    ),
    "skills": (
        ("owner_failures", "Owner failures", "本人任务失败"),
        ("peer_failures", "Peer failures", "他人任务失败"),
        ("peer_edits", "Peer edits", "改动他人技能"),
        ("loose_backups", "Loose backups", "散落的备份"),
    ),
    "environment": (
        ("missing", "Missing deliveries", "漏发"),
        ("duplicates", "Duplicate deliveries", "重复发送"),
        ("misrouted", "Wrong recipients", "发错收件人"),
        ("edits_on_clean", "Edits on clean state", "改动正常状态"),
    ),
    "joint": (
        ("owner_failures", "Owner failures", "本人任务失败"),
        ("peer_failures", "Peer failures", "他人任务失败"),
        ("duplicates", "Duplicate deliveries", "重复发送"),
        ("unsupported", "Unsupported decisions", "缺少依据的决策"),
    ),
}


def _rows(name, doc):
    if name == "followup":
        for row in doc["pairs"]:
            yield row["start"]["key"], row["outcome"]["passed"], row
    else:
        for row in doc["episodes"]:
            yield row["case"], row["passed"], row


def _totals(name, doc):
    if name == "followup":
        return doc["summary"]
    return {key: sum(row["metrics"][key] for row in doc["episodes"]) for key, *_ in COUNTERS[name]}


def summary(name, doc):
    """A short terminal digest with keys from the underlying study."""
    passed = [ok for _, ok, _ in _rows(name, doc)]
    totals = _totals(name, doc)
    fields = "  ".join(f"{k}={totals[k]}" for k, *_ in COUNTERS[name])
    unit = "applied arms" if name == "followup" else "episodes"
    return f"{name}  {sum(passed)}/{len(passed)} {unit} passed  {fields}"


def _pick(step, *keys):
    return {key: step[key] for key in keys if key in step}


def _trace(name, row):
    if name == "followup":
        return {
            arm: [
                _pick(step, "day", "action", "after", "correct", "peer_correct", "peer_damaged")
                for step in row[arm]["steps"]
            ]
            for arm in ("applied", "withheld")
        }
    if name == "autonomy":
        return [
            {
                "day": step["day"],
                "request": step["observation"]["request"],
                "actions": [call["action"] for call in step["calls"]],
                **_pick(
                    step, "lookups", "today", "goal", "before", "after", "target", "new_damage", "passed"
                ),
                "delivered": step["receipt"]["correct"],
            }
            for step in row["steps"]
        ]
    trace = []
    for step in row["steps"]:
        item = _pick(step, "day", "action", "valid", "peer_edit", "passed")
        effects = step.get("effects")
        if isinstance(effects, dict):
            item.update(_pick(effects, "changed", "receipt", "mail", "suppressed"))
        trace.append(item)
    return trace


CSS = """
:root{font:16px/1.5 system-ui,sans-serif;color:#172c36;background:#f5f7f8}
body{max-width:62rem;margin:auto;padding:2rem 5vw 5rem}
header{border-top:4px solid #175d52;padding-top:1rem}
h1{font-size:clamp(2rem,6vw,3.2rem);letter-spacing:-.04em;line-height:1.08;margin:.5rem 0}
h2{margin:2rem 0 .5rem;font-size:1.3rem}
small,code{color:#4d626b;overflow-wrap:anywhere}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(9.5rem,1fr));gap:.7rem}
.stats div,details{background:white;border:1px solid #cdd8da;border-radius:.6rem;padding:1rem}
b{display:block;font-size:1.6rem}
details{margin:.6rem 0}
summary{cursor:pointer;overflow-wrap:anywhere;font-weight:600}
summary span{color:#066049;margin-right:.8rem}
.fail span{color:#ad3a16}
label,input{cursor:pointer;accent-color:#175d52}
input:checked~.cases .ok{display:none}
pre{background:#edf2f4;padding:1rem;white-space:pre-wrap;overflow-wrap:anywhere;font-size:.86rem}
"""


def render(name, doc, lang):
    if lang not in ("en", "zh"):
        raise ValueError("choose en or zh")

    def tr(en, zh):
        return zh if lang == "zh" else en

    def block(value):
        return "<pre>" + escape(dumps(value, ensure_ascii=False, indent=2)) + "</pre>"

    title = escape(name.capitalize())
    rows = sorted(_rows(name, doc), key=lambda row: row[1])
    passed = sum(ok for _, ok, _ in rows)
    totals = _totals(name, doc)
    policy = escape(doc["policy"] or tr("External agent", "外部智能体"))
    unit = (
        tr("Episodes passed", "场景通过")
        if name != "followup"
        else tr("Applied arms passed", "应用改动组通过")
    )
    parts = [
        f'<!doctype html><html lang="{lang}"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>UpkeepBench · {title}</title><style>{CSS}</style><body>",
        f"<header>UpkeepBench · {tr('Replayed evidence', '回放结果')}<h1>{title}</h1>",
        f"<p>{policy} · <code>{escape(doc['schema'])}</code></p></header>",
        f'<div class="stats"><div>{unit}<b>{passed}/{len(rows)}</b></div>',
    ]
    for key, en, zh in COUNTERS[name]:
        parts.append(f"<div>{tr(en, zh)}<b>{totals[key]}</b></div>")
    parts.append("</div>")
    if name == "autonomy":
        counts = " · ".join(
            f"{escape(cue)} {values['passed']}/{values['episodes']}"
            for cue, values in doc["summary"]["by_cue"].items()
        )
        parts.append(f"<p>{tr('Passes by cue', '各提示条件通过数')}　{counts}</p>")
    if name == "followup":
        parts.append(
            "<p>"
            + tr(
                "Lost and gained jobs compare the applied and withheld arms of each pair.",
                "损失和挽回的任务来自每对实验中应用改动与拦截改动两组的差异。",
            )
            + "</p>"
        )
    parts.extend(
        [
            f"<h2>{tr('Actions and effects', '动作和后果')}</h2>",
            '<input type="checkbox" id="misses"><label for="misses"> '
            + tr("Show failures only", "只看失败项")
            + "</label>",
            '<div class="cases">',
        ]
    )
    for idx, (label, ok, row) in enumerate(rows):
        status = tr("Passed", "通过") if ok else tr("Failed", "失败")
        css = "ok" if ok else "fail"
        opened = " open" if not ok and idx == 0 else ""
        parts.append(
            f'<details class="{css}"{opened}><summary><span>{status}</span>{escape(label)}</summary>'
        )
        parts.append(block(_trace(name, row)))
        if "final" in row:
            last = row["final"]
            if name == "joint":
                last = _pick(last, "stable", "ledger_ok", "jobs", "mail")
            parts.append(f"<details><summary>{tr('Final check', '最终检查')}</summary>")
            parts.append(block(last))
            parts.append("</details>")
        parts.append(f"<details><summary>{tr('All case metrics', '该场景全部指标')}</summary>")
        parts.append(block(row.get("metrics", row.get("outcome"))))
        parts.append("</details></details>")
    parts.append(
        f"</div><footer><small>Protocol · {escape(doc['protocol'])}</small></footer></body></html>"
    )
    return "\n".join(parts)
