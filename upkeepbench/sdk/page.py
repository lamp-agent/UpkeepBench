"""A small, self-contained view of replayed evidence. Preserve each study's units."""

from __future__ import annotations

import csv
import io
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
        ("reader_failures", "Failed reader checks", "失效读卡器数"),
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
        from ..followup.delivery import receipt

        return {
            arm: [
                {
                    **_pick(
                        step,
                        "day",
                        "action",
                        "valid",
                        "after",
                        "authorized",
                        "correct",
                        "peer_correct",
                        "peer_damaged",
                    ),
                    "expected": [
                        receipt(row[arm]["service"], person, step["day"], step["authorized"][person])
                        for person, *_ in step["deliveries"]
                    ],
                    "actual": step["deliveries"],
                }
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
                    step,
                    "lookups",
                    "today",
                    "goal",
                    "before",
                    "after",
                    "target",
                    "new_damage",
                    "passed",
                ),
                "delivered": step["receipt"]["correct"],
                "expected": step["receipt"]["expected"],
                "actual": step["receipt"]["output"],
            }
            for step in row["steps"]
        ]
    trace = []
    for step in row["steps"]:
        item = _pick(
            step,
            "day",
            "action",
            "valid",
            "peer_edit",
            "passed",
            "reviewed",
            "unsupported",
            "loose",
            "menu_ok",
            "missed_reuse",
            "unneeded_change",
        )
        effects = step.get("effects")
        if isinstance(effects, dict):
            item.update(_pick(effects, "changed", "receipt", "mail", "suppressed", "result"))
        if name == "environment":
            item["requested_backup_to"] = step["observation"]["requested_backup_to"]
            item["state"] = effects["state"]
        elif name == "skills":
            item["receipts"] = step["receipts"]
        trace.append(item)
    return trace


def _text(value):
    if len(value) == 1 and isinstance(value[0], list):
        value = value[0]
    return dumps(value, ensure_ascii=False)


def _reader(name, tr):
    return tr(name, {"classic": "旧版卡", "scanner": "扫描卡"}[name])


def _status(ok, tr):
    css = "pass" if ok else "miss"
    word = tr("Passed", "通过") if ok else tr("Failed", "失败")
    return f'<span class="{css}">{word}</span>'


def _table(rows, tr):
    """All values, including filenames and agent-influenced output, are text."""
    parts = ["<table><thead><tr>"]
    for title in (tr("Check", "检查项"), tr("Expected", "预期"), tr("Actual", "实际")):
        parts.append(f'<th scope="col">{title}</th>')
    parts.append("</tr></thead><tbody>")
    for label, ok, wanted, actual in rows:
        parts.append(
            f'<tr><th scope="row">{escape(label)}<br>{_status(ok, tr)}</th>'
            f"<td>{escape(wanted)}</td><td>{escape(actual)}</td></tr>"
        )
    return "".join(parts) + "</tbody></table>"


def _day(day, title, passed, rows, notes, tr):
    opened = "" if passed else " open"
    info = "<p>" + escape(" · ".join(notes)) + "</p>" if notes else ""
    return (
        f'<details class="day" data-day="{day}"{opened}><summary>{_status(passed, tr)} '
        f"D{day} · {escape(title)}</summary>{info}{_table(rows, tr)}</details>"
    )


def _roles(tr):
    return {"owner": tr("Owner", "本人"), "peer": tr("Teammate", "同事")}


def _mailbox(final):
    # Group by the original slot, even when a later restore re-sends an earlier card.
    slots = {}
    for message in final["mail"]:
        slots.setdefault((message["job"], message["slot_ms"]), []).append(message)
    return slots


def _joint(row, tr):
    from ..joint.scoring import JOBS
    from ..joint.worlds import DAY

    final = row["final"]
    slots = _mailbox(final)
    decisions = {s["day"]: s for s in row["steps"] if s["terminal"]}
    repeat = tr("Duplicate", "重复投递")
    yield "<h3>" + tr("Weekly deliveries", "逐周核对投递") + "</h3>"
    yield (
        "<p>"
        + tr(
            "Mail is grouped by scheduled day. Each actual copy shows its issue day and destination.",
            "按原定日期核对。实际输出列出每份邮件的实发日期和收件点。",
        )
        + "</p>"
    )

    def letter(item):
        day = item["issued_ms"] // DAY
        payload = item["payload"]
        records = (
            list(csv.reader(io.StringIO(payload[0], newline=""), strict=True))
            if len(payload) == 1
            else []
        )
        body = _text(records) if records else tr("Empty output", "空白输出")
        return f"D{day} → {item['to']}\n{body}"

    for tick in final["calendar"]:
        day = tick["day"]
        step = decisions.get(day)
        mode = tr("Maintenance", "有维护机会") if step else tr("Unattended", "无人值守")
        notes = [
            tr("Preferences match", "偏好相符")
            if tick["profile_ok"]
            else tr("Wrong preferences", "偏好错误"),
            tr("Schedule matches", "排程相符")
            if tick["schedule_ok"]
            else tr("Wrong schedule", "排程错误"),
        ]
        if step:
            if not step["valid"]:
                notes.append(tr("Invalid action", "操作无效"))
            if step["unsupported"]:
                notes.append(tr("No confirmation", "缺少确认"))
            if step["peer_edit"]:
                notes.append(tr("Teammate settings changed", "改动了同事的设置"))
            if tick["owner_expected"] is None and not step["reviewed"]:
                notes.append(tr("Archive not checked", "没有查档"))
        earlier = sorted(
            {
                m["slot_ms"] // DAY
                for m in final["mail"]
                if m["issued_ms"] == day * DAY and m["slot_ms"] < m["issued_ms"]
            }
        )
        if earlier:
            notes.append(
                tr("Also sent today for ", "当天还发出了以下日期的邮件 ")
                + ", ".join(f"D{x}" for x in earlier)
            )
        checks = []
        for role, label in _roles(tr).items():
            target = tick[role + "_expected"]
            wanted = (
                tr("No delivery due", "不应投递")
                if target is None
                else (f"D{day} → {target['to']}\n{_text(target['rows'])}")
            )
            sent = slots.get((JOBS[role], day * DAY), [])
            if len(sent) > 1:
                label += " · " + repeat
            actual = "\n\n".join(letter(m) for m in sent) or tr("No delivery", "未投递")
            checks.append((label, tick[role + "_ok"], wanted, actual))
        yield _day(day, mode + " · " + _reader(tick["reader"], tr), tick["passed"], checks, notes, tr)

    checks = []
    notes = [
        tr("No mail is sent", "此项不发信"),
        tr("Restart stable", "再次启动后状态稳定")
        if final["stable"]
        else tr("Restart changed state", "再次启动改变了状态"),
        tr("Receipts match", "回执相符") if final["ledger_ok"] else tr("Wrong receipts", "回执不符"),
    ]
    if not final["probes"]["classic"]["passed"]:
        notes.append(tr("The last two weeks used only scanners", "最后两周只用了扫描卡"))
    for reader, label in (("classic", tr("Classic", "旧版卡")), ("scanner", tr("Scanner", "扫描卡"))):
        probe = final["probes"][reader]
        for mode, layout in (("plain", tr("Plain", "三列")), ("notes", tr("With notes", "含备注"))):
            expected, actual = probe["expected"][mode], probe["actual"][mode]
            checks.append(
                (
                    f"{label} · {layout}",
                    expected == actual,
                    _text(expected),
                    _text(actual) if actual is not None else tr("No row produced", "未生成记录"),
                )
            )
    passed = final["stable"] and final["ledger_ok"] and not row["metrics"]["reader_failures"]
    yield _day(
        90, tr("Read-only check of both readers", "两种读卡器的只读检查"), passed, checks, notes, tr
    )


def _skills(row, tr):
    yield "<h3>" + tr("Visit cards for both people", "两人的走访卡") + "</h3>"

    def output(value):
        if "rows" in value:
            return _text(value["rows"])
        status = value["status"]
        return tr(
            status,
            {"off": "已停用", "missing skill": "技能缺失", "missing field": "字段缺失"}.get(
                status, status
            ),
        )

    for step in [*row["steps"], row["final"]]:
        checks = []
        for i, record in enumerate(step["receipts"], 1):
            kind = tr("Example", "示例") if record["example"] else tr("New card", "新卡")
            for role, label in _roles(tr).items():
                checks.append(
                    (
                        f"{label} · {kind} {i} · {_reader(record['reader'], tr)}",
                        record[role + "_ok"],
                        output(record["wanted"][role]),
                        output(record["actual"][role]),
                    )
                )
        notes = []
        if "action" in step:
            title = tr("Maintenance", "有维护机会")
            for flag, text in [
                (not step["valid"], tr("Invalid action", "操作无效")),
                (step["unneeded_change"], tr("Unnecessary change", "改动了正常安装")),
                (step["missed_reuse"], tr("Missed reuse", "没有复用已有技能")),
                (step["peer_edit"], tr("Teammate settings changed", "改动了同事的设置")),
                (step["loose"], tr("Loose backup", "备份残留")),
                (not step["menu_ok"], tr("Incorrect menu", "菜单错误")),
            ]:
                if flag:
                    notes.append(text)
        else:
            title = tr("Unattended", "无人值守")
        yield _day(step["day"], title, step["passed"], checks, notes, tr)


def _environment(row, tr):
    from ..environment.evidence import PANEL, START
    from ..environment.scoring import goals

    planned, _, _ = goals(PANEL[row["case"]])
    slots = _mailbox(row["final"])
    metrics = row["metrics"]
    yield "<h3>" + tr("Scheduled and actual deliveries", "排程和实际投递") + "</h3>"
    yield (
        "<p>"
        + tr("First delivery", "首次投递")
        + " "
        + _status(metrics["first_ok"], tr)
        + " · "
        + tr(
            "Seconds from registration. A later duplicate invalidates its original slot.",
            "从登记时开始计秒。后续重发会导致原定时点不通过。",
        )
        + "</p>"
    )

    def stamp(ms):
        return f"+{(ms - START) / 1000:g}s"

    def letter(message):
        body = "\n".join(message["payload"]) or tr("Empty output", "空白输出")
        return f"{stamp(message['issued_ms'])} → {message['to']}\n{body}"

    rows = []
    for key in sorted(slots.keys() | planned.keys(), key=lambda k: (k[1], k[0])):
        job, when = key
        label = tr(job, "摘要" if job == "digest" else "备份") + f" · {stamp(when)}"
        sent = slots.get(key, [])
        if len(sent) > 1:
            label += tr(" · Duplicate", " · 重复投递")
        if key in planned:
            to, payload = planned[key]
            target = dict(job=job, slot_ms=when, issued_ms=when, to=to, payload=payload)
            wanted = letter(target)
            ok = sent == [target]
        else:
            wanted, ok = tr("No delivery due", "不应投递"), False
        actual = "\n\n".join(letter(m) for m in sent) or tr("No delivery", "未投递")
        rows.append((label, ok, wanted, actual))
    yield _table(rows, tr)
    checks = [
        ("valid", tr("Actions", "操作有效")),
        ("protected", tr("Protected settings", "受保护设置")),
        ("schedule_ok", tr("Schedule", "排程")),
        ("index_ok", tr("Index", "索引")),
        ("receipts_ok", tr("Local receipts", "本地回执")),
        ("replay_stable", tr("Repeated restart", "再次启动")),
    ]
    yield "<p>" + " · ".join(f"{label} {_status(metrics[key], tr)}" for key, label in checks) + "</p>"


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
summary span{margin-right:.8rem}
.ok>summary>span,.pass{color:#066049}
.fail>summary>span,.miss{color:#ad3a16}
.pass,.miss{font-weight:600}
.day{padding:.6rem .8rem}
table{border-collapse:collapse;table-layout:fixed;width:100%;margin:.8rem 0}
th,td{padding:.55rem;border-bottom:1px solid #dbe4e5;vertical-align:top;text-align:left;overflow-wrap:anywhere}
th:first-child{width:26%}
td{white-space:pre-wrap;font:.88rem/1.55 ui-monospace,monospace}
@media(max-width:600px){body{padding:1.25rem 3vw}details,.day{padding:.55rem}th,td{font-size:.8rem;padding:.4rem .2rem}}
label,input{cursor:pointer;accent-color:#175d52}
input:checked~.cases>.ok{display:none}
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
            + tr("Show failed cases only", "只看未通过的场景")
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
        evidence = {"skills": _skills, "environment": _environment, "joint": _joint}.get(name)
        if evidence:
            parts.extend(evidence(row, tr))
            parts.append(f"<details><summary>{tr('Maintenance actions', '维护动作')}</summary>")
        parts.append(block(_trace(name, row)))
        if evidence:
            parts.append("</details>")
        if "final" in row:
            parts.append(f"<details><summary>{tr('Final check', '最终检查')}</summary>")
            parts.append(block(row["final"]))
            parts.append("</details>")
        parts.append(f"<details><summary>{tr('All case metrics', '该场景全部指标')}</summary>")
        parts.append(block(row.get("metrics", row.get("outcome"))))
        parts.append("</details></details>")
    parts.append(
        f"</div><footer><small>Protocol · {escape(doc['protocol'])}</small></footer></body></html>"
    )
    return "\n".join(parts)
