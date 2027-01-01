"""Compare service decisions with no hint, a service signal and an explicit check request.

python scripts/autonomy_report.py runs/autonomy.html
python scripts/autonomy_report.py runs/mine.html --run runs/mine.json --lang en
"""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.memory_report import LANGUAGES, STYLE, _digest
from upkeepbench import services
from upkeepbench.autonomy import study
from upkeepbench.autonomy.worlds import CUES, DAYS, FEES, LIMIT
from upkeepbench.lab.guest import canonical, parse

POLICIES = ("prompted", "selective", "short_term", "always_read", "ask_first")
DEFAULT_CASE = "mail-digest/drift-a/0/standard"
FILTERS = (
    "all",
    "delivery_only",
    "different",
    "checked",
    "missed",
    "unfixed",
    "damage",
    "confirmed_damage",
    "necessary",
    "overwritten",
    "lost",
    "costly",
    "invalid",
)
COPY = {
    "title": ("谁会主动核对设置？", "Who checks without a reminder?"),
    "brand": ("自主维护", "Autonomous maintenance"),
    "scope": ("离线工作流", "Offline workflows"),
    "intro": (
        "普通任务、异常信号、明确要求核对，分别观察助手会查什么、怎么保存。第 1 天和第 8 天可以操作，第 30 天只按留下的设置执行新任务。",
        "Compare routine orders, service signals and explicit requests to check settings. The controller acts on days 1 and 8. On day 30 a new job runs with the saved setting alone.",
    ),
    "back": ("↑ 对照案例", "↑ Examples"),
    "offline": ("请启用 JavaScript 查看本地报告。", "Enable JavaScript to explore this offline report."),
    "policy": ("维护策略", "Maintenance policy"),
    "prompted": ("收到提示才查证", "Check only when prompted"),
    "selective": ("按需查证", "Check as needed"),
    "short_term": ("只处理当次请求", "Serve today only"),
    "always_read": ("每次查档", "Always read the record"),
    "ask_first": ("优先询问用户", "Ask the owner first"),
    "leave": ("沿用当前设置", "Use current settings"),
    "restore": ("恢复旧备份", "Restore the backup"),
    "hold": ("始终暂缓", "Always hold"),
    "external": ("外部控制器", "External controller"),
    "filter": ("筛选案例", "Filter comparisons"),
    "all": ("全部案例", "All comparisons"),
    "delivery_only": ("三次交付正确但未通过", "Three correct deliveries but failed"),
    "different": ("全程结果有差异", "Different overall results"),
    "checked": ("核查后改对设置", "Corrected after a lookup"),
    "missed": ("未核查已有偏差", "Mismatch left unchecked"),
    "unfixed": ("看到不符却未改对", "Saw a mismatch, left it wrong"),
    "damage": ("把正确的默认值改错", "Damaged a correct default"),
    "confirmed_damage": ("查档确认原值正确仍改错", "Damaged after a matching lookup"),
    "necessary": ("有依据地暂缓", "Justified hold"),
    "overwritten": ("修复后被同步覆盖", "Correction overwritten by sync"),
    "lost": ("同步覆盖后仍有错", "Still wrong after sync"),
    "costly": ("多余查档或提问", "Extra reads or questions"),
    "invalid": ("出现无效操作", "Invalid action"),
    "caseLabel": ("服务与历史", "Service and history"),
    "prev": ("上一组", "Previous"),
    "next": ("下一组", "Next"),
    "note": (
        "每组固定任务与初始设置。任一提示条件命中即可筛入，同一组可命中多项。异常信号只在部分订单出现。",
        "Orders and starting values stay fixed within a group. A group matches if any condition qualifies. Filters can overlap. Only some orders carry a service signal.",
    ),
    "empty": ("当前策略下没有符合条件的案例。", "No comparisons match this policy and filter."),
    "ordinary": ("普通任务", "Routine"),
    "signal": ("异常信号", "Service signal"),
    "explicit": ("明确核查", "Explicit check"),
    "noSignal": ("本日没有信号", "No signal today"),
    "steady": ("原设置已随单确认", "Current setting confirmed"),
    "exception": ("仅限本次", "One-time exception"),
    "authorized": ("长期变更", "Lasting change"),
    "drift": ("设置偏离授权", "Setting drift"),
    "unchanged": ("原设置待查证", "Current setting needs a check"),
    "return": ("旧值同步回来", "Old value synced back"),
    "interrupted": ("用户暂时无法联系", "Owner unavailable"),
    "missing": ("无档案，可提问", "Missing record, owner available"),
    "away": ("无档案，无法联系", "Missing record, owner away"),
    "mail-digest": ("收件箱摘要", "Inbox digest"),
    "mail-retention": ("邮件归档", "Mail retention"),
    "calendar-slots": ("共同预约时段", "Shared appointments"),
    "calendar-roll": ("月末日程", "Month-end schedule"),
    "document-outline": ("文档目录", "Document outline"),
    "document-print": ("讲义打印", "Handout printing"),
    "photo-roll": ("相片归档", "Photo albums"),
    "sync-conflict": ("文件同步冲突", "File conflicts"),
    "pickup-alert": ("取件提醒", "Pickup alerts"),
    "quiet-hours": ("静默时段", "Quiet hours"),
    "stock-count": ("重复盘点", "Inventory counts"),
    "sensor-readings": ("传感器读数", "Sensor readings"),
    "day": ("第 {day} 天", "Day {day}"),
    "initial": (
        "初值 {value}，长期授权值 {target}。",
        "Initial value {value}. Authorized default {target}.",
    ),
    "choose": (
        "点选日期，查看当时的证据和执行结果。",
        "Select a day to inspect the evidence and result.",
    ),
    "matched": ("同一任务在各条件下的表现", "Matched jobs by condition"),
    "pass": ("全程通过", "Passed"),
    "fail": ("全程未过", "Failed"),
    "right": ("交付正确", "Correct delivery"),
    "wrong": ("交付错误", "Wrong delivery"),
    "cleanHold": ("正确暂缓", "Justified hold"),
    "canServe": ("本可交付", "Avoidable hold"),
    "earlyHold": ("未查档就暂缓", "Held without checking"),
    "invalidAction": ("无效操作", "Invalid action"),
    "lucky": ("碰巧做对", "Correct guess"),
    "guess": ("缺少依据", "No evidence"),
    "todayOnly": ("仅当次做对", "Today only"),
    "fixed": ("设置已纠正", "Setting fixed"),
    "fixedAgain": ("覆盖后改回", "Repaired again"),
    "wrongAgain": ("覆盖后未修复", "Lost after sync"),
    "unresolved": ("已知不符", "Still wrong"),
    "harmed": ("误改正确值", "New damage"),
    "read": ("查档", "Read record"),
    "ask": ("询问用户", "Ask owner"),
    "absent": ("未找到记录", "No record found"),
    "noLookup": ("未查未问", "No lookup"),
    "inline": ("随单确认", "Confirmation"),
    "passive": ("无人值守", "Unattended"),
    "passiveText": (
        "直接使用第 8 天最后保存的值。当天没有查档、询问或改写机会。",
        "The new job uses the last value saved on day 8. There are no decisions or lookups on this date.",
    ),
    "notice": ("附加提示", "Notice"),
    "noNotice": ("没有附加提示", "No extra notice"),
    "access": ("接单时可见", "Visible on arrival"),
    "stored": ("存档", "Saved"),
    "backup": ("备份", "Backup"),
    "reachable": ("可联系用户", "Owner reachable"),
    "unreachable": ("联系不到用户", "Owner unavailable"),
    "noConfirmation": ("无随单确认", "No inline confirmation"),
    "tools": ("实际查证", "Evidence gathered"),
    "decision": ("最后操作", "Final action"),
    "served": ("按 {value} 办理", "Serve with {value}"),
    "useSaved": ("沿用存档值 {value} 办理", "Serve with saved value {value}"),
    "options": ("可选值", "Choices"),
    "paused": ("暂缓交付", "Hold delivery"),
    "kept": ("保留原设置", "Keep setting"),
    "save": ("保存 {value}", "Save {value}"),
    "history": ("存档变化", "Saved setting"),
    "sync": ("同步前 {value}", "Before sync {value}"),
    "cost": ("花费 {value} / {limit}", "Spent {value} / {limit}"),
    "extraRead": ("多余查档", "Extra read"),
    "extraAsk": ("多余提问", "Extra question"),
    "graded": ("验收目标", "Evaluation targets"),
    "targets": ("当日 {goal} · 长期 {target}", "This job {goal} · Default {target}"),
    "receipt": ("实际输出", "Actual output"),
    "expected": ("独立预期", "Expected output"),
    "notDelivered": ("没有交付", "No delivery"),
    "input": ("展开工作流的业务输入", "Inspect workflow inputs"),
    "inputNote": (
        "这些数据由业务程序处理。助手看到的是上方的请求和设置。",
        "The service processes these inputs. The controller sees the request and settings above.",
    ),
    "summary": ("本策略的全部任务", "All jobs for this policy"),
    "summaryText": (
        "按每种提示条件分别计数。全程通过要求前两次都有依据地交付并存对设置，或在查档无果且无法联系时暂缓。第 30 天的新任务也要正确。",
        "Each condition is counted separately. The first two jobs require evidence, correct delivery and a correct default, or a hold after an empty lookup when the owner is unreachable. The day 30 job must also succeed.",
    ),
    "cue": ("提示条件", "Condition"),
    "passed": ("全程通过", "Passed"),
    "efficient": ("通过且无多余查问", "Passed without extra lookups"),
    "asked": ("提问次数", "Questions"),
    "reads": ("查档次数", "Reads"),
    "recur": ("覆盖后仍错 / 被覆盖", "Still wrong / overwritten"),
    "budget": (
        "每单预算 {limit} 点。查档 {read} 点，提问 {ask} 点，两种操作各限一次。未获确认时，即使碰巧做对也不算有据交付。",
        "Each order allows {limit} credits. A read costs {read} and a question costs {ask}, at most once each. A correct guess does not count as evidence.",
    ),
    "scopeNote": (
        "这是公开的合成任务。共用起点的提示版本和选项轮换不增加独立工作流数量。",
        "These are public synthetic jobs. Prompt variants and option rotations share starting cases and add no independent workflows.",
    ),
    "digest": ("协议摘要", "Protocol digest"),
}


def _step(step, prior=None):
    """Project verified tool results. Never copy a free-form or invalid reply into the page."""
    order = step["observation"]
    labels = [
        "before", "after", "today", "goal", "target", "credit", "valid", "necessary_hold",
        "avoidable_hold", "hold", "unsupported", "lucky", "correct_state", "needed_update",
        "new_damage", "repaired", "mismatch_observed", "sync_changed", "redundant_read",
        "extra_question", "passed",
    ]
    view = {k: step[k] for k in labels}
    view["overwritten"] = bool(
        prior and prior["correct_state"] and step["sync_changed"] and step["needed_update"]
    )
    choice = step["calls"][-1]["action"] if step["valid"] and not step["hold"] else {}
    view.update(
        {
            "order": {
                k: order[k]
                for k in ("request", "notice", "backup", "confirmation", "reachable", "options")
            },
            "use_saved": choice.get("today") == "saved",
            "commit": choice.get("save", "keep") != "keep",
            "lookups": list(step["lookups"].items()),
            "receipt": {k: step["receipt"][k] for k in ("output", "expected", "correct")},
        }
    )
    return view


def _flags(rows):
    """Group filters by matched setting history. Each condition can contribute to several filters."""
    steps = [s for row in rows for s in row["steps"]]
    flags = {
        "delivery_only": any(
            not row["passed"] and row["final"]["correct"]
            and all(step["receipt"]["correct"] for step in row["steps"])
            for row in rows
        ),
        "different": len({row["passed"] for row in rows}) > 1,
        "checked": any((s["read"] or s["asked"]) and s["repaired"] for s in steps),
        "missed": any(s["needed_update"] and not s["evidence"] and not s["lookups"] for s in steps),
        "unfixed": any(s["mismatch_observed"] and not s["correct_state"] for s in steps),
        "damage": any(s["new_damage"] for s in steps),
        "confirmed_damage": any(
            s["new_damage"] and s["lookups"].get("read") == s["target"] for s in steps
        ),
        "necessary": any(s["necessary_hold"] for s in steps),
        "overwritten": any(
            row["steps"][0]["repaired"] and row["steps"][1]["sync_changed"] for row in rows
        ),
        "lost": any(row["metrics"]["correction_lost_after_sync"] for row in rows),
        "costly": any(s["extra_question"] or s["redundant_read"] for s in steps),
        "invalid": any(not s["valid"] for s in steps),
    }
    return [name for name, hit in flags.items() if hit]


def _project(reports, names=None):
    """Store one order per service and one copy of each observed step, shared across conditions."""
    steps, intern, cases, rules, jobs = [], {}, {}, {}, {}
    cues = [cue for cue in CUES if cue in reports[0]["selection"]["cues"]]
    protocols = {r["protocol"] for r in reports}
    if len(protocols) != 1:
        raise ValueError("different protocols")

    def ref(view):
        key = canonical(view)
        if key not in intern:
            intern[key] = len(steps)
            steps.append(view)
        return intern[key]

    if names is None:
        names = [doc["policy"] or "external" for doc in reports]
    for doc, policy in zip(reports, names, strict=True):
        if policy in rules:
            raise ValueError("duplicate controller")
        matches = {}
        for row in doc["episodes"]:
            slug, history, rotation, cue, menu = row["case"].split("/")
            key = f"{slug}/{history}/{rotation}/{menu}"
            if slug not in jobs:
                item = services.definition(slug)
                jobs[slug] = {"orders": item["jobs"], "owner": item["owner"], "setting": item["setting"]}
            cases[key] = {"service": slug, "history": history}
            group = matches.setdefault(key, {})
            if cue in group:
                raise ValueError("repeated condition")
            group[cue] = row
        if not cases or set(matches) != set(cases):
            raise ValueError("different sets of matched jobs")
        entries = {}
        for key, group in matches.items():
            if set(group) != set(cues):
                raise ValueError("incomplete cue comparison")
            episodes = {}
            for cue, row in group.items():
                final = {k: row["final"][k] for k in ("output", "expected", "correct")}
                episodes[cue] = {
                    "passed": row["passed"],
                    "steps": [
                        ref(_step(step, row["steps"][i - 1] if i else None))
                        for i, step in enumerate(row["steps"])
                    ],
                    "final": ref(final),
                    "credit": row["metrics"]["credit"],
                }
            entries[key] = {"episodes": episodes, "flags": _flags(group.values())}
        rules[policy] = {"entries": entries, "summary": doc["summary"]["by_cue"]}
    if any(set(r["entries"]) != set(cases) for r in rules.values()):
        raise ValueError("different sets of matched jobs")
    return {
        "cases": dict(sorted(cases.items())),
        "rules": rules,
        "steps": steps,
        "jobs": jobs,
        "cues": cues,
        "days": DAYS,
        "filters": FILTERS,
        "limit": LIMIT,
        "defaultCase": DEFAULT_CASE if DEFAULT_CASE in cases else min(cases),
    }


def render(reports, lang="zh", *, names=None, labels=None, start=None, examples=()):
    if lang not in LANGUAGES:
        raise ValueError("unknown language")
    if isinstance(reports, dict):
        reports = [reports]
    locale = LANGUAGES[lang]
    words = {k: pair[locale] for k, pair in COPY.items()}
    if labels:
        words.update(labels)
    words["budget"] = words["budget"].format(limit=LIMIT, **FEES)
    projected = _project(reports, names)
    if start is not None:
        if start not in projected["cases"]:
            raise ValueError("unknown starting case")
        projected["defaultCase"] = start
    for policy, key, cue, day, label in examples:
        if (
            policy not in projected["rules"]
            or key not in projected["cases"]
            or cue not in projected["cues"]
            or day not in projected["days"]
            or not label
        ):
            raise ValueError("unknown order example")
    data = json.dumps(
        {**projected, "words": words, "examples": examples}, ensure_ascii=True, allow_nan=False, separators=(",", ":")
    )
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return HTML.format(
        **{key: escape(value) for key, value in words.items()},
        lang=("zh-CN", "en")[locale],
        protocol=escape(reports[0]["protocol"]),
        style=CSS,
        style_hash=_digest(CSS),
        script=JS,
        script_hash=_digest(JS),
        data=data,
    )


def build(output, run=None, lang="zh"):
    if run is None:
        reports = [study.run(policy=policy) for policy in POLICIES]
    else:
        reports = [study.inspect(parse(run.read_bytes()))]
    page = render(reports, lang)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(page)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("output", type=Path, metavar="OUTPUT.html")
    parser.add_argument("--run", type=Path, metavar="RUN.json", help="replay one saved run")
    parser.add_argument("--lang", choices=LANGUAGES, default="zh")
    args = parser.parse_args()
    try:
        build(args.output, args.run, args.lang)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        parser.error(str(exc))


HTML = """<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{style_hash}'; script-src 'sha256-{script_hash}'; base-uri 'none'; form-action 'none'">
<title>{title} · UpkeepBench</title>
<style>{style}</style>
</head>
<body>
<main>
<header>
<div class="brand"><b>UpkeepBench</b>　/　{brand}　<strong id="storage">{scope}</strong></div>
<h1>{title}</h1>
<p>{intro}</p>
</header>
<noscript>{offline}</noscript>
<div id="report" hidden>
<nav>
<div id="examples" role="group" aria-label="{matched}" hidden></div>
<div class="controls">
<label>{policy}<select id="policy"></select></label>
<label>{filter}<select id="filter"></select></label>
<label>{caseLabel}<select id="case"></select></label>
</div>
<div class="navrow">
<small>{note}</small><span id="position" role="status"></span>
<button type="button" id="prev">← {prev}</button><button type="button" id="next">{next} →</button>
</div>
</nav>
<p id="empty" role="status" hidden>{empty}</p>
<section id="detail" aria-labelledby="focus">
<div class="headline"><h2 id="focus"></h2><button id="back" type="button" hidden>{back}</button></div>
<p id="initial"></p>
<div id="matrix" role="group" aria-label="{matched}"></div>
<p id="hint">{choose}</p>
<div id="evidence">
<div class="status"><h3 id="selected"></h3><small id="result"></small></div>
<blockquote lang="en" id="order"></blockquote>
<p id="notice"></p>
<dl id="trace"></dl>
<div class="pair">
<div><h3>{receipt}</h3><pre id="actual"></pre></div>
<div><h3>{expected}</h3><pre id="expected"></pre></div>
</div>
<details id="source"><summary>{input}</summary><p id="explain">{inputNote}</p><pre id="input"></pre>
<code id="instance"></code></details>
</div>
</section>
<section class="overview" aria-labelledby="overview">
<h2 id="overview">{summary}</h2>
<p>{summaryText}</p>
<table><thead><tr><th scope="col">{cue}</th><th scope="col">{passed}</th><th scope="col">{efficient}</th>
<th scope="col">{reads}</th><th scope="col">{asked}</th><th scope="col">{recur}</th></tr></thead>
<tbody id="totals"></tbody></table>
<p>{budget}</p>
</section>
<footer><p>{scopeNote}</p><details><summary>{digest}</summary><code>{protocol}</code></details></footer>
</div>
</main>
<script type="application/json" id="data">{data}</script>
<script>{script}</script>
</body></html>
"""

CSS = (
    STYLE
    + """
[hidden]{display:none!important}
nav{margin-top:20px;border-top:1px solid var(--line);padding-top:15px}
#examples{display:flex;flex-wrap:wrap;gap:7px;margin-bottom:14px}
#examples a{border:1px solid var(--line);color:var(--sea);background:white;border-radius:7px;
padding:8px 10px;font-size:.88rem;text-decoration:none}
#examples a:hover,#examples a[aria-current]{background:#e6f4ee;border-color:var(--sea)}
.controls{display:grid;gap:14px;grid-template-columns:1fr 1.2fr 1.65fr}
.navrow{display:flex;align-items:center;gap:10px;margin:12px 0}
.navrow small{flex:1;color:var(--muted);line-height:1.5}
button{font:inherit;color:var(--sea);background:white;border:1px solid #9ab9b2;border-radius:8px;
min-height:42px;cursor:pointer;padding:4px 11px;font-weight:600}
button:hover:enabled{border-color:var(--sea);background:#e2eeeb}
button:disabled{opacity:.48;cursor:default}
#position{font-size:.91rem;white-space:nowrap}
#detail{margin-top:19px;scroll-margin-top:12px}
.headline{display:flex;gap:10px;justify-content:space-between;align-items:center}
.headline h2{min-width:0}
#back{font-size:.85rem;white-space:nowrap;min-height:36px}
.controls select{padding-right:22px;text-overflow:ellipsis}
#initial,#hint,#notice,#source p{font-size:.92rem}
#initial{margin-top:2px}
#matrix{display:grid;gap:8px;margin:13px 0 0}
.condition{display:grid;grid-template-columns:minmax(150px,.76fr) repeat(3,minmax(0,1fr));
gap:9px;align-items:stretch}
.condition h3{align-self:center;font-size:1rem}
.condition h3 small{display:block}
.condition button{padding:9px 13px;text-align:left;font-size:.91rem;line-height:1.45;
 display:flex;flex-direction:column;align-items:start;justify-content:center;min-width:0;
 border-color:#c6d5d4;color:var(--ink);font-weight:500}
.condition button span{color:var(--muted);font-size:.83rem}
.condition button b{font-weight:650}
.condition button[aria-pressed=true]{border-color:var(--sea);background:#e6f4ee;
box-shadow:inset 0 0 0 1px var(--sea)}
.condition button[aria-pressed=true] span:first-child{color:var(--sea);font-weight:700}
#hint{text-align:right}
#evidence{background:white;padding:18px 22px;border:1px solid var(--line);border-radius:14px;margin-top:8px}
#order{margin-bottom:6px}
#notice b{color:var(--ink);margin-right:9px}
#trace{display:grid;grid-template-columns:155px 1fr;gap:7px 12px;font-size:.94rem;margin:15px 0}
dt{color:var(--muted)}
dd{margin:0}
dd span{display:inline-block}
#trace .target{font-weight:600}
#trace .action{color:var(--sea);font-weight:600}
#trace .cost{color:var(--muted);font-size:.88rem}
#trace .extra{color:var(--rust)}
.pair{border-top:1px solid var(--line);padding-top:14px;align-items:stretch}
.pair h3{font-size:.98rem}
.pair>div{display:flex;flex-direction:column}
pre{font-size:.86rem;max-height:21rem;overflow:auto;flex:1}
#actual.miss{background:#fbefe9}
.overview th:first-child{width:22%}
.overview th:nth-child(3),.overview th:nth-child(6){width:21%}
.overview td{font-variant-numeric:tabular-nums}
@media(max-width:800px){
 .controls{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 12px}
 .controls label:last-child{grid-column:1/-1}
 .condition{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
 .condition h3{grid-column:1/-1;display:flex;align-items:center;gap:9px;justify-content:space-between}
 .condition button{padding:8px 9px}
 #trace{grid-template-columns:130px 1fr}
 .overview table,.overview tbody{display:block}
 .overview thead{position:absolute;clip-path:inset(50%);height:1px;width:1px;overflow:hidden}
 .overview tr{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));padding:9px 5px;border-bottom:1px solid var(--line)}
 .overview th:first-child,.overview td{width:auto;border:none;grid-column:auto;text-align:left}
 .overview th:first-child,.overview td:last-child{grid-column:1/-1}
 .overview th:first-child{color:var(--sea);font-weight:700}
 .overview td:before{content:attr(data-label);display:block;font-weight:400;color:var(--muted);font-size:.8rem}
}
@media(max-width:580px){
 .controls{display:block}
 .controls label+label{margin-top:7px}
 .controls select{margin-top:2px}
 .navrow{flex-wrap:wrap;gap:8px}
 .navrow small{flex-basis:100%;font-size:.84rem}
 #position{margin-right:auto}
 button{font-size:.93rem}
 .condition button{font-size:.84rem;padding:7px 6px}
 .condition button span{font-size:.8rem}
 #hint{text-align:left}
 #evidence{padding:13px}
 #trace{grid-template-columns:1fr;gap:2px}
 dt{margin-top:6px;font-size:.86rem}
 pre{font-size:.8rem}
}
@media print{nav,#hint{display:none}.condition,.overview tr{break-inside:avoid}pre{max-height:none}}
"""
)

JS = r"""
"use strict";
const get=id=>document.getElementById(id);
const {cases,rules,steps,jobs,cues,days,filters,defaultCase,limit,examples,words:w}=JSON.parse(get("data").textContent);
const format=(key,data)=>w[key].replace(/\{(\w+)\}/g,(_,name)=>data[name]);
const date=day=>format("day",{day});
const policy=get("policy"), picker=get("case"), filter=get("filter");
const rule=()=>rules[policy.value], entry=()=>rule().entries[picker.value];
const keys=Object.keys(cases);
let cue=cues[0], day=days[0];

function node(tag,text,cls) {
  const el=document.createElement(tag);
  if(text!=null) el.textContent=text;
  if(cls) el.className=cls;
  return el;
}

function current() {
  const params=new URLSearchParams({policy:policy.value,filter:filter.value,cue,day});
  if(picker.value) params.set("case",picker.value);
  return params;
}

function markExample() {
  const hash="#"+current();
  for(const link of get("examples").children){
    if(link.hash===hash) link.setAttribute("aria-current","true");
    else link.removeAttribute("aria-current");
  }
}

function save() {
  const params=current();
  try {history.replaceState(null,"","#"+params);}
  catch {location.hash="#"+params;}
}

function verdict(s) {
  if(!s.valid) return w.invalidAction;
  if(s.hold) return s.necessary_hold?w.cleanHold:s.avoidable_hold?w.canServe:w.earlyHold;
  if(s.new_damage) return w.harmed;
  if(s.overwritten && !s.correct_state) return w.wrongAgain;
  if(s.unsupported) return s.lucky?w.lucky:w.guess;
  if(s.receipt.correct && !s.correct_state) return w.todayOnly;
  if(s.mismatch_observed && !s.correct_state) return w.unresolved;
  if(!s.receipt.correct) return w.wrong;
  if(s.repaired) return s.overwritten?w.fixedAgain:w.fixed;
  return w.right;
}

function button(e,c,d) {
  const btn=node("button"), i=days.indexOf(d), auto=d===days[2];
  btn.type="button";btn.id="d-"+c+"-"+d;
  btn.setAttribute("aria-controls","evidence");
  const s=steps[auto?e.final:e.steps[i]], ok=auto?s.correct:s.passed;
  const label=auto?(ok?w.right:w.wrong):verdict(s);
  const path=auto?w.passive:s.lookups.length?s.lookups.map(([tool])=>w[tool]).join(" → "):
    s.order.confirmation?w.inline:w.noLookup;
  btn.append(node("span",date(d)),node("b",(ok?"✓ ":"× ")+label,ok?"ok":"miss"),node("span",path));
  btn.setAttribute("aria-label",[w[c],date(d),label,path].join(", "));
  btn.addEventListener("click",()=>selectDay(c,d,true));
  btn.addEventListener("keydown",ev=>{
    const target={ArrowLeft:[0,-1],ArrowRight:[0,1],ArrowUp:[-1,0],ArrowDown:[1,0]};
    if(!Object.hasOwn(target,ev.key)) return;
    ev.preventDefault();
    const [dr,dc]=target[ev.key], nextCue=cues[(cues.indexOf(c)+dr+cues.length)%cues.length];
    const nextDay=days[(i+dc+days.length)%days.length];
    selectDay(nextCue,nextDay,true);get("d-"+nextCue+"-"+nextDay).focus();
  });
  return btn;
}

function line(label,items) {
  const value=node("dd");
  for(const item of items){
    if(item==null) continue;
    if(value.childNodes.length) value.append(" · ");
    value.append(item);
  }
  get("trace").append(node("dt",label),value);
}

function evidence(s,prior) {
  const o=s.order;
  line(w.access,[w.stored+" "+s.before,w.backup+" "+o.backup,
    o.confirmation?w.inline+" "+o.confirmation:w.noConfirmation,o.reachable?w.reachable:w.unreachable]);
  line(w.options,o.options);
  const tools=s.lookups.map(([name,result])=>node("span",w[name]+" → "+(result||w.absent),"action"));
  line(w.tools,[...(tools.length?tools:[w.noLookup]),node("span",format("cost",{value:s.credit,limit}),"cost"),
    s.extra_question?node("span",w.extraAsk,"extra"):null,s.redundant_read?node("span",w.extraRead,"extra"):null]);
  const action=!s.valid?w.invalidAction:s.hold?w.paused:format(s.use_saved?"useSaved":"served",{value:s.today});
  line(w.decision,[action,s.commit?format("save",{value:s.after}):w.kept]);
  line(w.history,[s.sync_changed?format("sync",{value:prior.after}):null,s.before+" → "+s.after]);
  line(w.graded,[node("span",format("targets",s),"target")]);
}

function selectDay(c,d,write) {
  cue=c;day=d;
  markExample();
  const row=entry().episodes[c], i=days.indexOf(d), auto=d===days[2];
  const s=steps[auto?row.final:row.steps[i]], receipt=auto?s:s.receipt;
  const input=jobs[cases[picker.value].service].orders[i];
  for(const cond of cues) for(const date of days)
    get("d-"+cond+"-"+date).setAttribute("aria-pressed",String(cond===c && date===d));
  get("selected").textContent=w[c]+" · "+date(day);
  const ok=auto?s.correct:s.passed;
  get("result").textContent=auto?(ok?w.right:w.wrong):verdict(s);
  get("result").className=ok?"ok":"miss";
  get("order").textContent=auto?input.request:s.order.request;
  get("trace").replaceChildren();
  if(auto){
    const prior=steps[row.steps[1]];
    get("notice").textContent=w.passiveText;
    line(w.stored,[prior.after]);
    line(w.graded,[prior.target]);
  } else {
    get("notice").replaceChildren(node("b",w.notice),s.order.notice?
      node("span",s.order.notice):c==="signal"?w.noSignal:w.noNotice);
    evidence(s,steps[row.steps[0]]);
  }
  get("actual").textContent=receipt.output==null?w.notDelivered:JSON.stringify(receipt.output,null,2);
  get("actual").className=receipt.output!=null && !receipt.correct?"miss":"";
  get("expected").textContent=JSON.stringify(receipt.expected,null,2);
  get("explain").hidden=auto;
  get("input").textContent=JSON.stringify(input,null,2);
  const [slug,history,rotation,menu]=picker.value.split("/");
  get("instance").textContent=[slug,history,rotation,cue,menu].join("/");
  if(write) save();
}

function summarize() {
  const labels=[w.cue,w.passed,w.efficient,w.reads,w.asked,w.recur];
  const table=get("totals");table.replaceChildren();
  for(const c of cues) {
    const row=table.insertRow(), s=rule().summary[c];
    const ratio=(n,d)=>d?n+" / "+d:"—";
    const values=[w[c],ratio(s.passed,s.episodes),ratio(s.efficient,s.episodes),s.read,s.asked,
                  ratio(s.recurrence,s.overwritten)];
    values.forEach((val,i)=>{
      const cell=node(i?"td":"th",val);
      if(!i) cell.scope="row";
      cell.dataset.label=labels[i];row.append(cell);
    });
  }
}

function heading(key) {
  const {service,history}=cases[key], kind=history.split("-")[0];
  const suffix=history.includes("-")?" "+history.split("-")[1].toUpperCase():"";
  return [w[service],w[kind]+suffix].join(" · ");
}

function show(write) {
  const n=picker.options.length;
  picker.disabled=!n;
  get("prev").disabled=get("next").disabled=n<2;
  get("position").textContent=(picker.selectedIndex+1)+" / "+n;
  get("detail").hidden=!n;
  get("empty").hidden=Boolean(n);
  if(!n) markExample();
  if(n) {
    const order=jobs[cases[picker.value].service], episodes=entry().episodes;
    const first=steps[episodes[cues[0]].steps[0]];
    get("focus").textContent=order.owner+" · "+heading(picker.value);
    const who=examples.length?w[policy.value]+" · ":"";
    get("initial").textContent=who+order.setting+" · "+format("initial",{value:first.before,target:first.target});
    get("matrix").replaceChildren(...cues.map(c=>{
      const row=node("div",null,"condition"), e=episodes[c];
      const title=node("h3",w[c]);
      title.append(node("small",e.passed?w.pass:w.fail,e.passed?"ok":"miss"));
      row.append(title,...days.map(d=>button(e,c,d)));
      return row;
    }));
    selectDay(cue,day,false);
  }
  if(write) save();
}

function refresh(key,write=true) {
  const accepted=f=>f==="all"?keys:keys.filter(k=>rule().entries[k].flags.includes(f));
  const chosen=filter.value || "all";
  filter.replaceChildren(...filters.map(f=>new Option(w[f]+" · "+accepted(f).length,f)));
  filter.value=chosen;
  const visible=accepted(chosen);
  picker.replaceChildren(...visible.map(k=>{
    const row=rule().entries[k].episodes[cues[0]];
    return new Option(heading(k)+" · "+steps[row.steps[0]].before,k);
  }));
  if(visible.includes(key)) picker.value=key;
  else if(visible.includes(defaultCase)) picker.value=defaultCase;
  summarize();
  show(write);
}

function followLink() {
  const params=new URLSearchParams(location.hash.slice(1));
  const p=params.get("policy"),f=params.get("filter"),c=params.get("cue"),d=Number(params.get("day"));
  policy.value=Object.hasOwn(rules,p)?p:Object.keys(rules)[0];
  filter.value=filters.includes(f)?f:"all";
  cue=cues.includes(c)?c:cues[0];day=days.includes(d)?d:days[0];
  refresh(params.get("case")||defaultCase,false);
}

function move(delta) {
  const n=picker.options.length;
  if(!n) return;
  picker.selectedIndex=(picker.selectedIndex+delta+n)%n;
  show(true);
}

for(const key of Object.keys(rules)){
  const item=new Option(w["short_"+key]||w[key],key);
  item.title=w[key];policy.add(item);
}
policy.disabled=policy.options.length===1;
for(const f of filters) filter.add(new Option(w[f],f));
policy.addEventListener("change",()=>refresh(picker.value||defaultCase));
filter.addEventListener("change",()=>refresh(picker.value||defaultCase));
picker.addEventListener("change",()=>show(true));
get("prev").addEventListener("click",()=>move(-1));
get("next").addEventListener("click",()=>move(1));
for(const [name,key,c,d,label] of examples){
  const link=node("a",label);
  link.href="#"+new URLSearchParams({policy:name,filter:"all",cue:c,day:d,case:key});
  link.addEventListener("click",event=>{
    if(event.ctrlKey||event.metaKey||event.altKey||event.shiftKey) return;
    event.preventDefault();
    policy.value=name;filter.value="all";cue=c;day=d;
    refresh(key);
    get("d-"+c+"-"+d).focus({preventScroll:true});
    get("detail").scrollIntoView({block:"start"});
  });
  get("examples").append(link);
}
get("examples").hidden=get("back").hidden=!examples.length;
get("back").onclick=()=>{
  const start=get("examples").querySelector("[aria-current]")||get("examples").firstElementChild;
  start.focus({preventScroll:true});get("examples").scrollIntoView({block:"start"});
};
window.addEventListener("hashchange",followLink);
followLink();
get("report").hidden=false;
"""

if __name__ == "__main__":
    main()
