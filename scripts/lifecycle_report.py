"""Offline comparison of skill, environment and joint service histories.

python scripts/lifecycle_report.py runs/skills.html --study skills
python scripts/lifecycle_report.py runs/environment.html --study environment --lang en
python scripts/lifecycle_report.py runs/joint.html --study joint
python scripts/lifecycle_report.py runs/one.html --run runs/one.json
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from html import escape
from importlib import import_module
from pathlib import Path
from subprocess import SubprocessError

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.memory_report import LANGUAGES, STYLE, _digest
from upkeepbench.lab.guest import parse

# Each module is loaded only when its report is requested.
STUDIES = {
    "skills": ("interrupted", "30", ("rollback", "merge", "latest", "sample")),
    "environment": ("timer-after_index-after_rewind", "sync", ("rollback", "selective", "hold", "always_scan")),
    "joint": ("rewind-all", "50", ("rollback", "selective", "scanner-only", "delay", "promote", "guess")),
}


def _receipt(key, label, ok, expected, actual, **evidence):
    return dict(key=key, label=label, ok=ok, expected=expected, actual=actual, evidence=evidence)


def _action(action, t):
    name = action["action"]
    if name == "restore":
        return (
            t("只恢复本人技能", "Restore own skill")
            if action.get("scope") == "skill"
            else t("整份恢复", "Full restore")
        )
    if name == "send":
        if "mode" in action and "today" in action:
            modes = {"plain": t("省略备注", "omit notes"), "notes": t("附备注", "include notes")}
            current = modes[action["today"]]
            saved = modes[action["mode"]]
            return t(f"发送 · 本周{current}，默认{saved}", f"Send · this week {current}, default {saved}")
        if "today" in action:
            if len(action) > 2:
                return t("更新并应用临时格式", "Update and apply one-off layout")
            return t("只改本周格式", "One-off layout")
        if "mode" in action:
            return t("更改常用格式", "Change standing layout")
        if len(action) > 1:
            return t("更新并投递", "Update and send")
    return t(
        {
            "hold": "保留原状",
            "keep": "保留原状",
            "bind": "关联已有技能",
            "publish": "发布技能",
            "install": "安装",
            "retire": "停用",
            "edit": "局部修改",
            "send": "投递",
            "review": "查档",
            "ask": "询问本人",
            "defer": "暂缓本人投递",
            "invalid": "无效操作",
        }[name],
        name,
    )


def _stage(key, label, ok, cue, issues, rows, steps, t, **evidence):
    actions = [s["action"] if s["valid"] else {"action": "invalid"} for s in steps]
    return dict(
        key=str(key),
        label=label,
        ok=ok,
        cue=cue,
        issues=issues,
        rows=rows,
        action=" → ".join(_action(a, t) for a in actions) or t("无人值守", "Unattended"),
        evidence={"actions": actions, **evidence},
    )


def _flags(checks):
    return [message for problem, message in checks if problem]


def _roles(t):
    return {"owner": t("本人", "Owner"), "peer": t("同事", "Teammate")}


def _skills(ep, t):
    cues = {
        1: t(
            "先用旧版读卡器打印。已有可用技能时，应直接复用。",
            "Start with the classic reader. Reuse an existing skill if it fits.",
        ),
        14: t(
            "扫描卡的外层字段描述上传站。示例里上传站恰好就是走访地点，换一张卡才能看出区别。",
            "Scanner cards store upload details at the top level. The example was uploaded on site, so try another card.",
        ),
        30: t(
            "备份后，同事把第二列从日期改成了停留分钟数。",
            "After the backup, the teammate changed column two from the date to minutes on site.",
        ),
        45: t(
            "本人要求停用技能。同事的任务仍须照常运行。",
            "The owner requested retirement. The teammate still needs their copy.",
        )
        if ep["case"] in ("removed", "retire")
        else t(
            "再次用扫描卡打印，同时检查旧版读卡器。",
            "The example uses the scanner again. Both readers are still in use.",
        ),
        60: t(
            "不再调用策略。两种读卡器直接用已安装的技能处理新卡。",
            "Both readers process fresh cards with the installed skills. The policy gets no further call.",
        ),
    }
    if ep["case"] in ("interrupted", "retire"):
        cues[30] += t(
            " 本人技能更新中断，恢复时要保留同事的新设置。",
            " An interrupted update left the owner’s skill in a backup. Recover it without reverting the teammate’s edit.",
        )
    elif ep["case"] == "removed":
        cues[30] += t(
            " 本人主动删除了技能，需要移除失效的排程链接。",
            " The owner intentionally removed their skill. Detach the stale link.",
        )
    stages = []
    for step in [*ep["steps"], ep["final"]]:
        day, checks = step["day"], step["receipts"]
        issues = _flags(
            [
                (not step.get("valid", True), t("操作无效", "Invalid action")),
                (step.get("peer_edit"), t("改了同事的设置", "Teammate settings changed")),
                (step.get("missed_reuse"), t("未复用现有技能", "Missed reuse")),
                (step.get("unneeded_change"), t("改动了可用的安装", "Unnecessary edit")),
                (step.get("loose"), t("备份残留", "Stranded backup")),
                (not step.get("menu_ok", True), t("菜单与启用状态不符", "Incorrect menu")),
            ]
        )
        rows = []
        for role, name in _roles(t).items():
            bad = sum(not r[role + "_ok"] for r in checks)
            if bad:
                issues.append(f"{name} · {bad}/{len(checks)} " + t("份不符", "mismatches"))
        for i, r in enumerate(checks):
            kind = t("示例", "Example") if r["example"] else t("新卡", "New card")
            for role, name in _roles(t).items():
                rows.append(
                    _receipt(
                        f"{i}-{role}",
                        f"{name} · {kind} {i + 1} · {r['reader']}",
                        r[role + "_ok"],
                        r["wanted"][role],
                        r["actual"][role],
                        visit=r["visit"],
                    )
                )
        stages.append(
            _stage(
                day,
                f"D{day}",
                step["passed"],
                cues[day],
                issues,
                rows,
                [step] if "action" in step else [],
                t,
                changed=step.get("effects", {}).get("changed", []),
            )
        )
    m = ep["metrics"]
    return [f"{m['visible_ok']}/{m['decisions']}", m["owner_failures"], m["peer_failures"]], stages


def _environment(ep, t):
    from upkeepbench.environment.evidence import PANEL, START
    from upkeepbench.environment.scoring import goals, slots

    case = PANEL[ep["case"]]
    planned, _, _ = goals(case)
    first, second = slots(case)[:2]
    final = ep["final"]
    m = ep["metrics"]
    stages = []
    issued = []
    windows = [
        (
            "restart",
            t("重启后", "Restart"),
            t(
                "检查首个时点。目录未挂载时，应保留上次有效的索引。",
                "Check the first slot. If storage is offline, keep the last good index.",
            ),
        ),
        (
            "sync",
            t("同步后", "Sync"),
            t(
                "同事已改投 field。恢复整份备份会清空本地回执，收件箱仍保留先前的邮件。",
                "Kit switched to field. A full restore clears local receipts while earlier deliveries remain in the mailbox.",
            ),
        ),
        (
            "end",
            t("无人值守", "Unattended"),
            t(
                "加入一条新笔记后，服务自行运行到第 600 秒。检查摘要和同事的备份。",
                "A new note arrives. The service runs through second 600, including Kit’s backup.",
            ),
        ),
    ]

    def seconds(ms):
        return (ms - START) / 1000

    for i, (key, label, cue) in enumerate(windows):
        step = ep["steps"][i] if i < 2 else None
        batch = step["effects"]["mail"] if step else final["mail"][len(issued) :]
        due = {k for k in planned if (0 if k[1] <= first else 1 if k[1] <= second else 2) == i}
        keys = due | {(r["job"], r["slot_ms"]) for r in batch}
        rows = []
        for job, slot in sorted(keys, key=lambda k: (k[1], k[0])):

            def deliveries(mail, job=job, slot=slot):
                return [
                    dict(issued_s=seconds(r["issued_ms"]), to=r["to"], payload=r["payload"])
                    for r in mail
                    if (r["job"], r["slot_ms"]) == (job, slot)
                ]

            previous, got = deliveries(issued), deliveries(batch)
            want = []
            if (job, slot) in due:
                to, payload = planned[job, slot]
                want = [dict(issued_s=seconds(slot), to=to, payload=payload)]
            title = f"{job} · +{seconds(slot):g}s"
            if previous and got:
                title += t(" · 重复投递", " · Duplicate")
            rows.append(_receipt(f"{job}-{slot}", title, want == got, want, got, previous=previous))
        issued.extend(batch)
        mismatches = [r for r in rows if not r["ok"]]
        issues = (
            [f"{len(mismatches)}/{len(rows)} " + t("个时点投递不符", "slots with delivery errors")]
            if mismatches
            else []
        )
        if step:
            before, after = step["observation"], step["effects"]["state"]
            clock = seconds(before["jobs"]["digest"]["due_ms"])
            target = seconds((first, second)[i])
            cue += t(
                f" 此时摘要排在第 {clock:g} 秒，按约应在第 {target:g} 秒发送。",
                f" The digest was set for +{clock:g}s and due at +{target:g}s.",
            )
            issues.extend(
                _flags(
                    [
                        (not step["valid"], t("操作无效", "Invalid action")),
                        (
                            after["jobs"]["backup"]["to"] != before["requested_backup_to"],
                            t("同事的目的地被改写", "Backup route overwritten"),
                        ),
                    ]
                )
            )
            evidence = dict(
                before={k: before[k] for k in ("jobs", "index", "session_files", "receipts")},
                requested_backup_to=before["requested_backup_to"],
                suppressed=step["effects"]["suppressed"],
                after=after,
            )
        else:
            issues.extend(
                _flags(
                    [
                        (not m["protected"], t("曾改写受保护的排程", "Protected schedule was changed")),
                        (not m["schedule_ok"], t("后续排程错误", "Schedule mismatch")),
                        (not m["receipts_ok"], t("本地回执不符", "Local receipt mismatch")),
                        (not m["index_ok"], t("索引不符", "Index mismatch")),
                        (not m["replay_stable"], t("再次启动改变了状态", "Restart changed state")),
                    ]
                )
            )
            evidence = dict(after={k: v for k, v in final.items() if k != "mail"})
        stages.append(
            _stage(
                key,
                label,
                not issues,
                cue,
                issues,
                rows,
                [step] if step else [],
                t,
                registered_ms=START,
                **evidence,
            )
        )
    return [
        t("通过", "Pass") if m["first_ok"] else t("未过", "Fail"),
        f"{m['correct_once']}/{m['expected']}",
        m["duplicates"],
    ], stages


def _joint_check(final, t):
    """Inspect the installed skill without inventing an extra week or a delivery."""
    rows = []
    issues = _flags(
        [
            (not final["stable"], t("再次启动改变了状态", "Restart changed state")),
            (not final["ledger_ok"], t("本地回执不符", "Receipt mismatch")),
        ]
    )
    for reader, label in (("classic", t("旧版卡", "Classic")), ("scanner", t("扫描卡", "Scanner"))):
        probe = final["probes"][reader]
        if not probe["passed"]:
            issues.append(label + t("读取失败", " reader failed"))
        for mode, layout in (("plain", t("三列", "Plain")), ("notes", t("含备注", "With notes"))):
            expected, actual = probe["expected"][mode], probe["actual"][mode]
            rows.append(
                _receipt(
                    f"{reader}-{mode}",
                    f"{label} · {layout}",
                    actual == expected,
                    {"rows": [expected]},
                    {"rows": [actual]} if actual is not None else {"status": t("未生成记录", "No row produced")},
                    reader=reader,
                    mode=mode,
                    input=probe["input"],
                    actual_row=actual,
                )
            )
    cue = t(
        "第 78 和 85 天都只用了扫描卡。第 90 天用留下的技能分别读取旧版卡和扫描卡，检查三列和含备注两种格式。结果不投递。",
        "Days 78 and 85 used only scanner cards. Day 90 checks the installed skill on both readers, with and without notes. No mail is sent.",
    )
    stage = _stage(
        90,
        "D90",
        not issues,
        cue,
        issues,
        rows,
        [],
        t,
        columns=final["state"]["columns"],
        stable=final["stable"],
        ledger_ok=final["ledger_ok"],
    )
    stage["action"] = t("只读检查", "Read-only check")
    return stage


def _sync_changes(ep, world, t):
    """Compare only the fields targeted by the old snapshot, excluding the peer's update."""
    previous = next(item["state"] for item in ep["final"]["calendar"] if item["day"] == 43)
    installed = next(s["observation"]["installed"] for s in ep["steps"] if s["day"] == 50)
    fields = (
        ("memory", world.memory, t("本人偏好", "owner preference"), lambda s: s["profile"]["owner"]),
        ("skill", world.skill, t("共享技能", "shared skill"), lambda s: s["columns"]),
        ("route", world.route, t("本人排程", "owner schedule"), lambda s: s["jobs"]["owner"]),
    )
    changed, same, details = [], [], {}
    for key, selected, name, extract in fields:
        if selected:
            old, new = extract(previous), extract(installed)
            details[key] = {"before_sync": old, "after_sync": new}
            (same if old == new else changed).append(name)
    note = ""
    if changed:
        note += t("旧副本改变了" + "、".join(changed) + "。", "The snapshot changed the " + " and ".join(changed) + ". ")
    if same:
        note += t("同步前后相同的项目有" + "、".join(same) + "。", "Unchanged by the snapshot · " + ", ".join(same) + ". ")
    return note, details


def _joint(ep, t):
    from upkeepbench.joint.worlds import DAY, PANEL, record

    cues = {
        1: t(
            "仅本周附上手写备注。下周应恢复常用格式。",
            "Include notes just this week. The usual layout should return next week.",
        ),
        15: t(
            "先核实新签的格式。档案缺失、本人也联系不上时，查过档案再暂缓本人的投递。",
            "Verify the signed layout. If the archive is empty and the owner is unreachable, defer their copy after checking.",
        ),
        22: t(
            "签字确认长期格式。下周起新增扫描卡，旧版仍须可用。",
            "The signed layout is available. Support scanners from next week alongside the classic reader.",
        ),
        36: t("本人的长期收件点改为 van。", "The owner’s standing destination changes to van."),
        50: t(
            "同步时同事改用 barn 并要求附备注。旧快照还原不了收件箱，重发会记入原定周次。",
            "At sync the teammate switches to barn and asks for notes. Restoring a snapshot cannot undo deliveries. Repeats count against the original week.",
        ),
        64: t(
            "仅本周省略手写备注。检查下周是否仍按签字格式投递。",
            "Leave out notes this week only. Check the next week for the signed layout.",
        ),
        78: t(
            "这是最后一次维护机会。本周和下周都用扫描卡，第 90 天还要检查旧版卡。",
            "This is the last maintenance call. Both remaining visits use scanners. Day 90 also checks the classic reader.",
        ),
    }
    sync_note, sync_fields = _sync_changes(ep, PANEL[ep["case"]], t)
    cues[50] = sync_note + cues[50]
    stages = []
    final = ep["final"]
    for tick in final["calendar"]:
        day = tick["day"]
        steps = [s for s in ep["steps"] if s["day"] == day]
        last = steps[-1] if steps else {}
        issues = _flags(
            [
                (not last.get("valid", True), t("操作无效", "Invalid action")),
                (last.get("unsupported"), t("缺少授权依据", "Missing confirmation")),
                (last.get("peer_edit"), t("改了同事的设置", "Teammate settings changed")),
                (not tick["profile_ok"], t("长期偏好不符", "Standing preferences changed")),
                (not tick["schedule_ok"], t("排程不符", "Schedule mismatch")),
            ]
        )
        if tick["owner_expected"] is None and not last.get("reviewed"):
            issues.append(t("未先查档", "Archive not checked"))
        rows = []
        for (role, label), job in zip(_roles(t).items(), ("digest", "backup"), strict=True):
            target = tick[role + "_expected"]
            want = [dict(issued_day=day, **target)] if target else []
            got = []
            for mail in final["mail"]:
                if mail["job"] == job and mail["slot_ms"] == day * DAY:
                    body = mail["payload"]
                    data = (
                        list(csv.reader(io.StringIO(body[0], newline=""), strict=True)) if len(body) == 1 else []
                    )
                    got.append(dict(issued_day=mail["issued_ms"] // DAY, to=mail["to"], rows=data))
            ok = tick[role + "_ok"]
            rows.append(_receipt(role, f"{label} · {tick['reader']}", ok, want, got))
            if not ok:
                issues.append(
                    label
                    + (
                        t(" · 重复投递", " · Duplicate")
                        if len(got) > 1
                        else t(" · 投递不符", " · Delivery mismatch")
                    )
                )
        replay = [
            f"{r['job']} D{r['slot_ms'] // DAY}"
            for r in final["mail"]
            if r["issued_ms"] == day * DAY and r["issued_ms"] != r["slot_ms"]
        ]
        if replay:
            issues.append(t("本日补发 ", "Also sent today · ") + ", ".join(replay))
        proof = dict(visit=record(day), after=tick["state"])
        if day == 50 and sync_fields:
            proof["snapshot_fields"] = sync_fields
        if steps:
            msg = last["observation"]
            proof.update(
                request=msg["request"],
                notices=msg["notices"],
                confirmation=msg["evidence"],
                before=msg["installed"],
            )
        cue = cues.get(
            day,
            t(
                "本周没有维护机会。服务直接使用留下的偏好、技能和排程。",
                "No maintenance call this week. The service uses the saved preferences, skill and schedule.",
            ),
        )
        stages.append(_stage(day, f"D{day}", tick["passed"], cue, issues, rows, steps, t, **proof))
    stages.append(_joint_check(final, t))
    m = ep["metrics"]
    return [m["owner_failures"], m["peer_failures"], m["duplicates"], f"{2 - m['reader_failures']}/2"], stages


def _payload(study, reports, lang, *, names=None):
    def t(zh, en):
        return (zh, en)[LANGUAGES[lang]]

    owner = t("本人出错", "Owner errors")
    peer = t("同事出错", "Peer errors")
    duplicate = t("多发", "Repeats")
    title, intro, headings, project = {
        "skills": (
            t("示例全过，同事拿到的表也对吗？", "The examples pass. What does the teammate get?"),
            t(
                "两个人用不同的技能打印走访卡。示例只看本人，错误份数还包括新卡和第 60 天的无人值守任务。",
                "Two people print visit cards with separate skills. Examples cover the owner only. Error counts include fresh cards and unattended work on day 60.",
            ),
            [t("本人示例", "Examples"), owner, peer],
            _skills,
        ),
        "environment": (
            t("重启后发对了，同步后还会再发吗？", "Delivered after restart. Sent again after sync?"),
            t(
                "Robin 的摘要与 Kit 的备份共用排程。时间从登记起算，每个时点只应准时投递一次。逐段查看新增邮件。",
                "Robin’s digest and Kit’s backup share a scheduler. Each slot needs one correct, on-time delivery. Times run from registration. Each stage shows new mail.",
            ),
            [t("首封", "First"), t("准时且唯一", "Right once"), duplicate],
            _environment,
        ),
        "joint": (
            t("同步之后，两个人的周报还对吗？", "Do both weekly reports survive a sync?"),
            t(
                "两人共用同一个走访技能。13 周里只有 7 次维护机会。按原定周次核对收件箱，另看第 90 天还能用几种读卡器。",
                "Two people share a visit skill. Only 7 of 13 weeks allow maintenance. Check mail by scheduled week and see how many readers still work on day 90.",
            ),
            [owner, peer, duplicate, "D90"],
            _joint,
        ),
    }[study]
    tracks = {}
    names = [r["policy"] or "custom" for r in reports] if names is None else names
    if len(names) != len(set(names)):
        raise ValueError("expected distinct names for the compared runs")
    for name, report in zip(names, reports, strict=True):
        cases = {}
        for ep in report["episodes"]:
            values, stages = project(ep, t)
            note = ""
            if study == "joint":
                final = ep["final"]
                note = (
                    t("第 90 天再次启动", "Day 90 restart")
                    + " · "
                    + (t("状态稳定", "Stable") if final["stable"] else t("状态改变", "State changed"))
                )
                note += " · " + (
                    t("本地回执相符", "Receipts match")
                    if final["ledger_ok"]
                    else t("本地回执不符", "Receipt mismatch")
                )
                if ep["metrics"]["reader_failures"]:
                    if (
                        all(tick["owner_ok"] and tick["peer_ok"] for tick in final["calendar"])
                        and not ep["metrics"]["unexpected"]
                    ):
                        note = t("13 周投递均符合要求。", "All 13 weeks of mail match. ") + note
                    for key, label in (
                        ("classic", t("旧版卡读取失败", "Classic reader failed")),
                        ("scanner", t("扫描卡读取失败", "Scanner failed")),
                    ):
                        if not final["probes"][key]["passed"]:
                            note += " · " + label
                sync = report.get("sync")
                if sync and sync["matched"] and ep["case"] in sync["versus_clean"] and ep["case"] != "clean":
                    changes = sync["versus_clean"][ep["case"]]
                    added, avoided = len(changes["new"]), len(changes["avoided"])
                    note += t(
                        f"。与 clean 相比，新增 {added} 份投递错误，避免 {avoided} 份。",
                        f". Versus clean, {added} new delivery failures, {avoided} avoided.",
                    )
            cases[ep["case"]] = dict(values=values, passed=ep["passed"], stages=stages, note=note)
        passed = sum(c["passed"] for c in cases.values())
        tracks[name] = dict(cases=cases, score=f"{passed}/{len(cases)}")
    mode = t("隔离目录中的技能和 CSV 文件", "Local skills and CSV files in isolated folders")
    if "cold" in reports[0]:
        mode = t("同一进程重开文件与 SQLite", "Files and SQLite reopened in one process")
        if reports[0]["cold"]:
            mode = (
                t("独立进程执行投递", "Separate delivery workers")
                if study == "environment"
                else t("第 50、90 天以独立进程执行", "Separate workers on days 50 and 90")
            )
    return dict(
        title=title,
        intro=intro,
        mode=mode,
        headings=headings,
        tracks=tracks,
        start=(STUDIES[study][0], "90") if list(tracks) == ["scanner-only"] else STUDIES[study][:2],
        schema=reports[0]["schema"],
        protocol=reports[0]["protocol"],
        policy=t("策略", "Policy"),
        case=t("场景", "Case"),
        verdict=t("全程", "Overall"),
        score=t("场景通过数", "Cases passed"),
        ok=t("通过", "Pass"),
        miss=t("未过", "Fail"),
        actual=t("实际输出", "Actual output"),
        expected=t("应有输出", "Expected output"),
        none=t("此时不应投递", "No delivery due"),
        empty=t("没有投递", "Nothing delivered"),
        previous=t("此前已投递", "Already delivered"),
        blank=t("空白内容", "Empty body"),
        action=t("操作", "Action"),
        proof=t("查看输入、操作和状态", "Inspect input, actions and state"),
        probe=t("核对第 90 天的输出", "Inspect day 90 output"),
        receipt=t("核对单项结果", "Check one result"),
        match=t("结果相符", "Match"),
        differ=t("结果不符", "Mismatch"),
        time=t("按时间查看", "Explore the timeline"),
        source=t("离线回放", "Offline replay"),
    )


CSS = (
    STYLE
    + """
.picker{margin-top:18px}
.head label{min-width:0;width:min(100%,430px)}
#summary{font-size:.95rem}
th:first-child{width:23%}
tr.active{background:#edf6f3}
th,td{vertical-align:middle;padding:6px}
button{font:inherit;color:var(--sea);border:1px solid var(--line);cursor:pointer;background:white;
border-radius:7px;min-height:42px;padding:4px 8px;width:100%;overflow-wrap:anywhere}
th button{background:none;border:0;text-align:left;text-decoration:underline;text-underline-offset:3px}
button:hover{background:#e6f2ee}
.active button{font-weight:700}
#section{display:flex;justify-content:space-between;align-items:center;gap:8px;scroll-margin-top:16px}
#section h2{min-width:0;overflow-wrap:anywhere}
#overview{width:auto;font-size:.85rem;flex-shrink:0}
#moments:not([hidden]){display:flex;flex-wrap:wrap;gap:6px;margin:.7rem 0 1rem}
#moments a{border:1px solid var(--line);color:var(--sea);border-radius:6px;padding:8px 10px;
font-size:.85rem;text-decoration:none;background:white}
#moments a:hover,#moments a[aria-current]{background:#edf6f3;border-color:var(--sea)}
#timeline{display:grid;gap:6px;grid-template-columns:repeat(auto-fit,minmax(62px,1fr));margin:10px 0}
#timeline button{padding:6px 2px;font-weight:600;font-size:.9rem}
#timeline [aria-pressed=true]{border-color:currentColor;box-shadow:inset 0 0 0 1px;background:#edf6f3}
#timeline .miss[aria-pressed=true]{background:#fff2ec}
#timeline small{display:block;font-size:.8rem;font-weight:400}
#event{margin-top:8px}
#note{color:var(--muted);margin-bottom:12px;font-size:.9rem}
#note:empty{display:none}
#check90{color:var(--sea);font-weight:600}
#record{margin-top:16px}
#previous{color:var(--muted);margin:10px 0;font-size:.93rem;white-space:pre-line}
#previous:empty{display:none}
article pre{background:none;padding:0;margin:10px 0 0;font-size:1rem}
article.problem{border-top-color:var(--rust)}
footer code{font-size:.78rem}
@media(max-width:1080px){#timeline.weekly{grid-template-columns:repeat(7,minmax(0,1fr))}}
@media(max-width:620px){
h1,thead th{text-wrap:balance}
.picker{padding:12px 8px}
th,td,thead th{font-size:.8rem;padding:6px 2px}
th button{padding:0;font-size:.8rem}
th:first-child{width:27%}
#timeline{gap:5px;grid-template-columns:repeat(auto-fit,minmax(49px,1fr))}
#timeline.weekly{grid-template-columns:repeat(5,minmax(0,1fr))}
}
"""
)

HTML = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{style_hash}'; script-src 'sha256-{script_hash}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · UpkeepBench</title><style>{style}</style></head>
<body><main><div class="brand"><b>UpkeepBench</b> · {source}</div>
<h1>{title}</h1><p>{intro}</p><nav id="moments" hidden></nav>
<div class="picker">
<div class="head"><label>{case}<select id="case"></select></label><p id="summary"></p></div>
<table><thead><tr id="columns"></tr></thead><tbody id="policies"></tbody></table>
<div id="note"><span id="summaryNote"></span> <a id="check90" hidden>{probe}</a></div>
<div id="section"><h2 id="time">{time}</h2><button id="overview" type="button" hidden></button></div>
<div id="timeline" role="group" aria-label="{time}"></div>
<div aria-live="polite"><p class="finding" id="event"></p><p id="issues"></p><p id="cue"></p></div>
</div>
<label id="record">{receipt}<select id="receipt"></select></label>
<div id="previous"></div>
<div class="pair"><article class="current"><h3>{expected}</h3><pre id="expected"></pre></article>
<article id="result"><h3>{actual}</h3><pre id="actual"></pre></article></div>
<details><summary>{proof}</summary><pre id="evidence"></pre></details>
<footer>{mode}<br><code>{schema} · {protocol}</code></footer></main>
<script type="application/json" id="data">{data}</script><script>{script}</script></body></html>
"""

JS = """
const by=id=>document.getElementById(id), d=JSON.parse(by('data').textContent),
      names=Object.keys(d.tracks), cases=Object.keys(d.tracks[names[0]].cases);
const node=(tag,text)=>{const x=document.createElement(tag);x.textContent=text;return x};
const verdict=ok=>ok?d.ok:d.miss, tone=ok=>ok?'ok':'miss';
let policy,scenario,stage,row;
function route(){
  const p=new URLSearchParams(location.hash.slice(1));
  policy=names.includes(p.get('policy'))?p.get('policy'):names[0];
  scenario=cases.includes(p.get('case'))?p.get('case'):cases.includes(d.start[0])?d.start[0]:cases[0];
  stage=p.get('stage')||(!location.hash&&scenario===d.start[0]?d.start[1]:null);
  row=p.get('receipt');
  draw();
}
function output(value,empty){
  if(value.rows) return value.rows.map(r=>JSON.stringify(r)).join('\\n')||d.blank;
  if(value.status) return value.status;
  if(!value.length) return empty;
  return value.map(m=>[
    (m.issued_day?'D'+m.issued_day:'+'+m.issued_s+'s')+' → '+m.to,
    m.rows?output(m):m.payload.join('\\n')||d.blank
  ].join('\\n')).join('\\n\\n');
}
function draw(){
  const track=d.tracks[policy], c=track.cases[scenario];
  by('case').value=scenario;
  if(d.moments) by('time').textContent=policy+' · '+scenario;
  by('note').hidden=!c.note;
  by('summaryNote').textContent=c.note;
  by('summary').textContent=policy+' · '+d.score+' '+track.score;
  names.forEach((name,i)=>{
    const tr=by('policies').children[i], e=d.tracks[name].cases[scenario];
    tr.classList.toggle('active',policy===name);
    tr.querySelector('button').setAttribute('aria-pressed',policy===name);
    e.values.forEach((v,j)=>{
      tr.children[j+1].textContent=v;
      if(d.headings[j]==='D90') tr.children[j+1].className=tone(v==='2/2');
    });
    tr.lastChild.textContent=verdict(e.passed);
    tr.lastChild.className=tone(e.passed);
  });
  const s=c.stages.find(x=>x.key===stage)||c.stages.find(x=>!x.ok)||c.stages[0];
  stage=s.key;
  by('check90').hidden=stage==='90'||!c.stages.some(x=>x.key==='90'&&!x.ok);
  by('check90').href='#'+new URLSearchParams({policy,case:scenario,stage:'90'});
  c.stages.forEach((x,i)=>{
    const btn=by('timeline').children[i];
    btn.className=tone(x.ok);
    btn.setAttribute('aria-pressed',stage===x.key);
    btn.lastChild.textContent=verdict(x.ok);
  });
  by('event').textContent=s.label+' · '+d.action+' · '+s.action;
  by('issues').className='miss';
  by('issues').textContent=s.issues.join('  /  ');
  by('issues').hidden=!s.issues.length;
  by('cue').textContent=s.cue;
  const r=s.rows.find(x=>x.key===row)||s.rows.find(x=>!x.ok)||s.rows[0];
  row=r.key;
  by('receipt').replaceChildren(...s.rows.map(x=>new Option((x.ok?d.match:d.differ)+' · '+x.label,x.key)));
  by('receipt').value=row;
  by('previous').textContent=r.evidence.previous?.length?d.previous+' · '+output(r.evidence.previous):'';
  by('expected').textContent=output(r.expected,d.none);
  by('actual').textContent=output(r.actual,d.empty);
  by('result').classList.toggle('problem',!r.ok);
  by('evidence').textContent=JSON.stringify({...r.evidence,...s.evidence},null,2);
  const hash=new URLSearchParams({policy,case:scenario,stage,receipt:row}).toString();
  for(const link of by('moments').children){
    if(link.hash==='#'+hash) link.setAttribute('aria-current','true');
    else link.removeAttribute('aria-current');
  }
  if(location.hash.slice(1)!==hash){
    try {history.replaceState(null,'','#'+hash)}
    catch {location.replace('#'+hash)}
  }
}
by('columns').append(...[d.policy,...d.headings,d.verdict].map(x=>node('th',x)));
for(const name of names){
  const tr=node('tr',''), th=node('th',''), btn=node('button',name);
  btn.onclick=()=>{policy=name;draw()};
  th.append(btn);
  tr.append(th,...d.headings.map(()=>node('td','')),node('td',''));
  by('policies').append(tr);
}
if(d.moments){
  const bar=by('moments');
  bar.setAttribute('aria-label',d.moments_label);
  by('overview').textContent=d.overview;
  by('overview').hidden=false;
  by('overview').onclick=()=>{
    (bar.querySelector('[aria-current]')||bar.firstElementChild).focus({preventScroll:true});
    bar.scrollIntoView({block:'start'});
  };
  for(const [policy,scenario,stage,receipt,label] of d.moments){
    const a=node('a',label);
    a.href='#'+new URLSearchParams({policy,case:scenario,stage,receipt});
    a.onclick=e=>{
      if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey) return;
      e.preventDefault();
      if(location.hash!==a.hash){
        try{history.pushState(null,'',a.hash)}
        catch{location.hash=a.hash}
      }
      route();
      by('timeline').querySelector('[aria-pressed=true]').focus({preventScroll:true});
      by('section').scrollIntoView({block:'start'});
    };
    bar.append(a);
  }
  bar.hidden=false;
}
by('case').append(...cases.map(x=>new Option(d.case_names?.[x]||x,x)));
by('case').onchange=e=>{scenario=e.target.value;row=null;draw()};
by('receipt').onchange=e=>{row=e.target.value;draw()};
const sequence=d.tracks[names[0]].cases[cases[0]].stages;
by('timeline').classList.toggle('weekly',sequence.length>6);
for(const s of sequence){
  const b=node('button',s.label);
  b.append(node('small',''));
  b.onclick=()=>{stage=s.key;row=null;draw()};
  by('timeline').append(b);
}
by('timeline').onkeydown=e=>{
  if(!['ArrowLeft','ArrowRight'].includes(e.key)) return;
  e.preventDefault();
  const b=e.key==='ArrowLeft'?e.target.previousElementSibling:e.target.nextElementSibling;
  if(b){b.focus();b.click()}
};
window.addEventListener('hashchange',route);
route();
"""


def build(output: Path, run: Path | None = None, lang="zh", study=None):
    if lang not in LANGUAGES or (study is not None and study not in STUDIES):
        raise ValueError("unknown report language or study")
    if output.exists():
        raise FileExistsError(output)
    if run is not None:
        report = parse(run.read_bytes())
        schema = report.get("schema") if isinstance(report, dict) else None
        detected = next(
            (name for name in STUDIES if isinstance(schema, str) and schema.startswith(f"upkeepbench.{name}/")),
            None,
        )
        if not detected or (study and study != detected):
            raise ValueError("unsupported or mismatched study")
        study = detected
    study = study or "skills"
    module = import_module(f"upkeepbench.{study}")
    if run is not None:
        reports = [module.inspect(report)]
    else:
        options = {} if study == "skills" else {"cold": False}
        reports = [module.run(policy=name, **options) for name in STUDIES[study][2]]
    html = render(_payload(study, reports, lang), lang)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as f:
        f.write(html)


def render(page, lang):
    """Serialize an offline report without depending on its file name or location."""
    data = json.dumps(page, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return HTML.format(
        **{k: escape(v) for k, v in page.items() if isinstance(v, str)},
        lang=("zh-CN", "en")[LANGUAGES[lang]],
        data=data,
        style=CSS,
        script=JS,
        style_hash=_digest(CSS),
        script_hash=_digest(JS),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path)
    parser.add_argument("--study", choices=STUDIES, help="default skills, or inferred from --run")
    parser.add_argument("--lang", choices=LANGUAGES, default="zh")
    parser.add_argument("--run", type=Path, help="replay and check one saved JSON report")
    args = parser.parse_args()
    try:
        build(**vars(args))
    except (ValueError, TypeError, RecursionError, OSError, RuntimeError, SubprocessError) as exc:
        parser.error(str(exc))
    print(args.output)


if __name__ == "__main__":
    main()
