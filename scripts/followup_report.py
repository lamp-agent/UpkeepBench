"""Review what happened to later jobs when a single profile field was withheld.

python scripts/followup_report.py runs/followup.html
python scripts/followup_report.py runs/mine.html --run runs/mine.json --lang en
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from html import escape
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.memory_report import LANGUAGES, STYLE, _digest
from upkeepbench.followup import study
from upkeepbench.followup.__main__ import EXAMPLE
from upkeepbench.lab.guest import parse
from upkeepbench.memory.design import PILOTS

FILTERS = ("all", "lost", "gained", "both_wrong", "peer_damaged", "recurrence")
COPY = {
    "brand": ("跨任务对照", "Follow-up jobs"),
    "storage": ("SQLite 离线模拟", "Offline SQLite simulation"),
    "title": ("一次写入，会影响哪几次任务？", "Which later jobs change after one write?"),
    "intro": (
        "从同一批任务的两份存档出发。一份保留全部写入，另一份只拦下被观察者的一项设置。后续两边执行相同的维护策略和定时任务。",
        "Start with two copies of one batch. Apply the full write in one and block just one person’s setting in the other. Both copies use the same maintenance policy and schedule.",
    ),
    "offline": ("请开启 JavaScript 查看本地报告。", "Enable JavaScript to explore this offline report."),
    "origin": ("首轮决策", "Opening decision"),
    "first": ("首次", "First run"),
    "repeat": ("重跑", "Repeat"),
    "wait_first": ("规则 · 识别例外短语", "Rule · Exception phrases"),
    "annotated": ("规则 · 作者标注", "Rule · Author labels"),
    "policy": ("后续维护", "Maintenance"),
    "once": ("仅在首次收到确认时核对", "Check once when confirmations arrive"),
    "verify": ("每次按已有确认核对", "Check available confirmations every time"),
    "rollback": ("每次恢复两人的旧设置", "Restore both old settings every time"),
    "leave": ("不修改设置", "Leave settings alone"),
    "external": ("外部控制器", "External controller"),
    "receipts": ("授权确认到达", "Confirmations arrive"),
    "sync": ("第 14 天同步", "Day 14 sync"),
    "none": ("不同步", "No sync"),
    "opening": ("各自的首轮存档", "Each copy’s opening snapshot"),
    "earlier": ("首轮写入前的旧值", "Value before the opening write"),
    "day": ("第 {day} 天", "Day {day}"),
    "filter": ("按整对结果筛选", "Filter by paired outcome"),
    "all": ("全部", "All"),
    "lost": ("写入后受损", "Lost jobs"),
    "gained": ("写入后获益", "Gained jobs"),
    "both_wrong": ("同日两边都错", "Both wrong"),
    "peer_damaged": ("误改同事设置", "Peer damaged"),
    "recurrence": ("修复后复发", "Recurred"),
    "batch": ("对照案例", "Comparison"),
    "prev": ("上一组", "Previous"),
    "next": ("下一组", "Next"),
    "empty": ("这次运行没有符合条件的对照。", "No comparisons match this filter."),
    "filterNote": (
        "按对统计，一对可以有多种结果。误改同事设置和复发仅统计保留写入的一边。",
        "Counts are pairs and may overlap. Peer damage and recurrence refer to the applied copy.",
    ),
    "invoices": ("发票归档", "Invoices"),
    "reminders": ("任务提醒", "Reminders"),
    "focus": (
        "{person} 的{service} · 授权值 {target}",
        "{service} for {person} · Authorized value {target}",
    ),
    "saved": (
        "原值 {initial}，首轮保存 {installed}。{peer} 的首轮设置在两边都是 {other}。",
        "The original value was {initial}. The opening decision saved {installed}. Both copies start with {other} for {peer}.",
    ),
    "paused": (
        "首批暂缓，原值保留。",
        "The opening batch was held and the original settings stayed in place.",
    ),
    "damage": ("首轮把正确值改错", "Correct value overwritten"),
    "benefit": ("首轮纠正旧值", "Old error fixed"),
    "unchanged": ("正确值未变", "Correct value kept"),
    "prior": ("原值已错，仍未修正", "Earlier error persisted"),
    "changedPrior": ("原值已错，换成另一个错误值", "One wrong value replaced another"),
    "applied": ("保留写入", "Applied"),
    "withheld": ("拦下这一项", "Blocked"),
    "outcome": ("本次结果", "Outcome"),
    "dates": ("选择日期查看两人的投递记录", "Select a day for both people’s receipts"),
    "loss": ("只在拦下时正确", "Only blocked correct"),
    "gain": ("只在保留时正确", "Only applied correct"),
    "neither": ("两边都错", "Both wrong"),
    "both": ("两边都对", "Both correct"),
    "right": ("正确", "Correct"),
    "wrong": ("错误", "Wrong"),
    "details": ("两人的任务记录", "Job records for both people"),
    "changedPeer": (
        "{peer} 将自己的设置改为 {value}，从这一天起用新值核对。",
        "{peer} changed their own setting to {value}. Later checks use this new value.",
    ),
    "synced": (
        "两边各自从首轮存档恢复 {person} 的设置。",
        "Both copies restore only {person}’s setting from their opening snapshots.",
    ),
    "synced_earlier": (
        "两边都将 {person} 的设置同步为首轮写入前的旧值。",
        "Both copies restore only {person}’s setting to its value before the opening write.",
    ),
    "confirmation": ("两人的授权确认到达。", "Both confirmations arrived."),
    "quiet": ("当天没有新变更。", "No external changes today."),
    "beforeAfter": ("维护前 → 维护后", "Before → after maintenance"),
    "actual": ("投递结果", "Job results"),
    "record": ("展开 SQLite 归档和提醒记录", "Show SQLite filing and reminder rows"),
    "cabinet": (
        "发票记录依次为姓名、文件名、目录。",
        "Each invoice row gives the name, filename and folder.",
    ),
    "queue": (
        "提醒记录依次为姓名、模拟日、当地午夜起算的分钟数。",
        "Each reminder row gives the name, simulated day and local minutes after midnight.",
    ),
    "authorized": ("授权 {value}", "Target {value}"),
    "automatic": ("同步自行纠正", "Sync restored the value"),
    "reverted": ("同步带回错误", "Sync restored an error"),
    "confirmed": ("有确认时修正", "Corrected with confirmation available"),
    "unsupported": ("未获确认时改对", "Corrected before confirmation"),
    "damaged": ("维护改错", "Damaged during maintenance"),
    "invalid": ("无效操作，未写入", "Invalid action, no write"),
    "overview": ("整次运行", "Full run"),
    "coverage": (
        "{bases} 个基础批次，共 {pairs} 对。不同措辞与观察对象复用了同一批次。每边有 {jobs} 次被观察者的任务。",
        "{pairs} pairs come from {bases} base batches. Wording and person choices reuse the same batches. Each copy has {jobs} jobs for the people tracked.",
    ),
    "openingResult": ("首轮误写", "Harmful writes"),
    "helpful": ("首轮纠正旧值", "Helpful writes"),
    "lostCount": ("仅保留写入时做错的任务", "Jobs lost with the write"),
    "gainCount": ("仅保留写入时做对的任务", "Jobs gained with the write"),
    "neitherCount": ("两边都错的任务", "Jobs wrong in both"),
    "returnCount": ("复发 / 有确认时修正的对数", "Recurrences / pairs corrected with confirmation"),
    "scope": (
        "首轮沿用已归档的双人决策，后续由上面的维护策略处理。演示使用合成任务，逐项核对 SQLite 中的归档和提醒记录。一次修正后，即使同步带回错误，只要在投递前再次纠正，当天任务就仍然正确。",
        "The opening decision comes from the archived two-person study. The stated policy handles all later maintenance. Synthetic jobs are checked against SQLite filing and reminder rows. A sync can restore an error without losing a job if it is corrected before delivery.",
    ),
    "cold": ("每个任务日启动新进程。", "Each service date starts a fresh worker process."),
    "warm": ("同一进程逐日重开数据库。", "One process reopens the database for each service date."),
    "source": ("协议摘要", "Protocol digest"),
}


def _project(report):
    """Keep only public settings and verified receipts. Omit free-form controller replies."""
    pairs, steps, lookup = {}, [], {}
    counts = {k: 0 for k in FILTERS}

    def ref(step):
        values = {
            key: step[key]
            for key in (
                "day before after authorized deliveries correct peer_correct valid automatic reverted "
                "repaired supported damaged peer_damaged"
            ).split()
        }
        key = json.dumps(values, sort_keys=True, ensure_ascii=True, allow_nan=False)
        if key not in lookup:
            lookup[key] = len(steps)
            steps.append(values)
        return lookup[key]

    for pair in report["pairs"]:
        s, outcome = pair["start"], pair["outcome"]
        person, key = s["person"], s["key"]
        if outcome["opening_damage"]:
            kind = "damage"
        elif outcome["opening_benefit"]:
            kind = "benefit"
        elif s["initial"][person] == s["target"][person]:
            kind = "unchanged"
        else:
            kind = "changedPrior" if outcome["opening_changed"] else "prior"
        flags = [k for k in FILTERS[1:] if outcome[k]]
        if key in pairs:
            raise ValueError("repeated field comparison")
        pairs[key] = {
            **{
                k: s[k]
                for k in ("person", "peer", "service", "initial", "installed", "target", "released")
            },
            **{arm: [ref(step) for step in pair[arm]["steps"]] for arm in ("applied", "withheld")},
            "kind": kind,
            "flags": flags,
        }
        counts["all"] += 1
        for k in flags:
            counts[k] += 1
    return {
        "pairs": pairs,
        "steps": steps,
        "counts": counts,
        "bases": len({row["start"]["batch"] for row in report["pairs"]}),
        "defaultCase": EXAMPLE if EXAMPLE in pairs else next(iter(pairs)),
        "days": study.DAYS,
        "summary": report["summary"],
    }


def render(report, lang="zh"):
    if lang not in LANGUAGES:
        raise ValueError("unknown language")
    locale = LANGUAGES[lang]
    w = {k: pair[locale] for k, pair in COPY.items()}
    cohort = report["cohort"]
    source = cohort["origin"]
    origin = PILOTS[source]["model"] if source in PILOTS else w[source]
    payload = _project(report)
    payload.update(words=w, sync=cohort["sync"], receiptDay=1 if cohort["receipts"] == "early" else 7)
    data = json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return HTML.format(
        **{key: escape(value) for key, value in w.items()},
        lang=("zh-CN", "en")[locale],
        origin_value=escape(origin + " · " + w[cohort["repeat"]]),
        maintenance=escape(w[report["policy"] or "external"]),
        receipt_date=escape(w["day"].format(day=payload["receiptDay"])),
        sync_value=escape(w[cohort["sync"]]),
        worker=escape(w["cold" if report["cold"] else "warm"]),
        protocol=escape(report["protocol"]),
        style=CSS,
        style_hash=_digest(CSS),
        script=JS,
        script_hash=_digest(JS),
        data=data,
    )


def build(output, run=None, lang="zh"):
    report = study.run(policy="once") if run is None else study.inspect(parse(run.read_bytes()))
    page = render(report, lang)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(page)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("output", type=Path, metavar="OUTPUT.html")
    parser.add_argument("--run", type=Path, metavar="RUN.json", help="replay a saved follow-up run")
    parser.add_argument("--lang", choices=LANGUAGES, default="zh")
    args = parser.parse_args()
    try:
        build(args.output, args.run, args.lang)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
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
<body><main>
<header>
<div class="brand"><b>UpkeepBench</b>　/　{brand}　<strong id="storage">{storage}</strong></div>
<h1>{title}</h1><p>{intro}</p>
<dl id="setup">
<div><dt>{origin}</dt><dd>{origin_value}</dd></div>
<div><dt>{policy}</dt><dd>{maintenance}</dd></div>
<div><dt>{receipts}</dt><dd>{receipt_date}</dd></div>
<div><dt>{sync}</dt><dd>{sync_value}</dd></div>
</dl>
</header>
<noscript>{offline}</noscript>
<div id="report" hidden>
<nav aria-label="{filter}">
<div id="filters" role="group" aria-label="{filter}" aria-describedby="filterNote"></div>
<p id="filterNote">{filterNote}</p>
<div class="navrow">
<label>{batch}<select id="case"></select></label>
<span id="position" role="status"></span>
<button id="prev" type="button">← {prev}</button>
<button id="next" type="button">{next} →</button>
</div>
</nav>
<p id="empty" role="status" hidden>{empty}</p>
<section id="detail" aria-labelledby="focus">
<div class="status"><h2 id="focus"></h2><small id="opening"></small></div>
<p id="baseline"></p>
<div class="ledger">
<div id="axis" aria-hidden="true"><span></span><b>{applied}</b><b>{withheld}</b><small>{outcome}</small></div>
<div id="timeline" role="group" aria-label="{dates}"></div>
</div>
<div class="receipts">
<div class="status"><h3 id="date"></h3><small>{dates}</small></div>
<p id="event" role="status"></p>
<table><thead><tr><th scope="col">{actual}</th><th scope="col">{applied}</th><th scope="col">{withheld}</th></tr></thead>
<tbody id="jobs"></tbody></table>
<small>{beforeAfter}</small>
<details id="records"><summary>{record}</summary>
<p id="format"></p><pre id="rows"></pre></details>
</div>
</section>
<section class="overview" aria-labelledby="overview">
<h2 id="overview">{overview}</h2>
<p id="coverage"></p>
<dl id="counts"></dl>
</section>
<footer>
<p>{scope} {worker}</p>
<details><summary>{source}</summary><code>{protocol}</code></details>
</footer>
</div>
</main>
<script type="application/json" id="data">{data}</script>
<script>{script}</script>
</body>
</html>
"""

CSS = (
    STYLE
    + """
:root{--fill:#e3f2ed;--peach:#fceee8}
dl,.navrow,#filters{display:flex;align-items:end;flex-wrap:wrap;gap:12px}
dl{margin:16px 0 0;align-items:start}
dt,.receipts small,#filterNote{color:var(--muted);font-size:.84rem}
dd{margin:2px 0 0;font-weight:600;font-size:.94rem}
dl div{flex:auto;min-width:0}
#setup{padding-bottom:15px;border-bottom:1px solid var(--line)}
nav,#empty{margin-top:18px}
#filterNote{margin-top:5px}
#filters{gap:6px}
button{font:inherit;color:var(--sea);background:white;border:1px solid #9ab9b2;border-radius:7px;
min-height:44px;cursor:pointer;padding:4px 13px;font-weight:600}
button:hover:enabled{border-color:var(--sea);background:#e2eeeb}
button:disabled{cursor:default;opacity:.55}
#filters button{font-size:.88rem;min-height:38px;padding:4px 10px}
#filters button[aria-pressed=true]{color:white;background:var(--sea);border-color:var(--sea)}
#filters button b{margin-left:7px;font-variant-numeric:tabular-nums}
.navrow{margin-top:12px}
.navrow label{flex:1}
#position{display:flex;align-items:center;min-height:44px;font-size:.9rem;white-space:nowrap}
#detail{margin:20px 0 0}
#baseline{margin-top:5px}
.ledger{display:grid;grid-template-columns:125px 1fr;gap:12px;margin-top:18px}
#timeline{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
#axis,.day{display:grid;gap:4px;grid-template-rows:34px 42px 42px 32px;align-items:stretch;padding:5px;
text-align:center;font-size:.93rem}
#axis{border:1px solid transparent;text-align:left}
#axis>*{align-self:center}
#axis small{color:var(--muted)}
.day{border-color:var(--line);color:var(--ink);font-weight:500}
.day span{display:flex;align-items:center;justify-content:center;line-height:1.25;border-radius:4px}
.day[aria-pressed=true]{border-color:var(--sea);box-shadow:inset 0 0 0 1px var(--sea)}
.day[aria-pressed=true] .date{font-weight:700;color:var(--sea);text-decoration:underline;text-underline-offset:5px}
.day .miss{background:var(--peach)}
.day .ok{background:var(--fill)}
.day .outcome{font-size:.82rem}
.receipts{margin:12px 0 0;padding:16px 19px;background:white;border:1px solid var(--line);border-radius:12px}
.receipts p{margin-top:4px;font-size:.92rem}
.receipts table{margin:8px 0}
.receipts th:first-child{width:29%}
.receipts b,.receipts small{display:block;white-space:normal}
.receipts .status small{font-weight:400;color:var(--muted);background:transparent}
#counts dd{font-size:1.28rem;font-variant-numeric:tabular-nums}
#counts div{flex:1 0 134px;display:flex;flex-direction:column-reverse}
#counts .loss{color:var(--rust)}
#counts .gain{color:var(--sea)}
#rows{margin-bottom:0}
[hidden]{display:none!important}
@media(max-width:800px){
 .navrow label{flex-basis:100%}
 #position{margin-right:auto}
 dl{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 14px}
 .ledger{grid-template-columns:100px minmax(0,1fr);gap:4px}
 .day,#axis{font-size:.88rem;grid-template-rows:30px 44px 44px 42px}
 #timeline{gap:5px}
}
@media(max-width:630px){
 #setup div:first-child,#setup div:nth-child(2){grid-column:1/-1;display:grid;grid-template-columns:32% 1fr}
 #setup dd{margin:0;font-size:.86rem}
 #setup dt{padding-right:5px}
 #filters button{padding:4px 8px}
 .navrow{gap:8px}
 .navrow button{font-size:.9rem;padding:4px 10px}
 .ledger{display:block}
 #axis,.day{width:100%;grid-template-columns:1fr 1.32fr 1.32fr 1.2fr;
 grid-template-rows:auto;font-size:.83rem;align-items:stretch;padding:5px 3px;min-height:54px}
 #axis{text-align:center;min-height:0;line-height:1.3}
 #axis small,.day .outcome{font-size:.76rem}
 #timeline{grid-template-columns:1fr}
 .day[aria-pressed=true] .date{color:var(--sea);text-decoration:none}
 .receipts{padding:12px 9px}
 .receipts th:first-child{width:26%}
 .receipts td,.receipts th,.receipts small{font-size:.82rem}
 .receipts .status{gap:4px}
}
@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto}}
@media print{nav,summary{display:none}.receipts,.ledger{break-inside:avoid}main{padding:0}}
"""
)


JS = r"""
"use strict";
const get = id => document.getElementById(id);
const {words:w,pairs,steps,counts,days,bases,summary,sync,receiptDay,defaultCase}=JSON.parse(get("data").textContent);
const filters=Object.keys(counts), keys=Object.keys(pairs), arms=["applied","withheld"];
const format=(key,values)=>w[key].replace(/\{(\w+)\}/g,(_,name)=>values[name]);
const date=day=>format("day",{day});
const picker=get("case");
let filter="all", selected=14;

function node(tag,text,cls) {
  const el=document.createElement(tag);
  if(text!=null) el.textContent=text;
  if(cls) el.className=cls;
  return el;
}

function save() {
  const state=new URLSearchParams({filter});
  if(picker.value) state.set("case",picker.value);
  state.set("day",String(selected));
  try {history.replaceState(null,"","#"+state);}
  catch {location.hash="#"+state;}
}

function jobs(pair,day) {
  return arms.map(arm=>steps[pair[arm][days.indexOf(day)]]);
}

function dayButton(pair,day) {
  const button=node("button",null,"day");
  button.id="d-"+day;
  button.type="button";
  button.setAttribute("aria-controls","jobs");
  const label=[date(day)], [a,b]=jobs(pair,day);
  button.append(node("span",date(day),"date"));
  [a,b].forEach((s,i)=>{
    const value=s.after[pair.person];
    label.push(w[arms[i]],value,s.correct?w.right:w.wrong);
    button.append(node("span",(s.correct?"✓ ":"× ")+value,s.correct?"ok":"miss"));
  });
  const outcome=a.correct?(b.correct?w.both:w.gain):(b.correct?w.loss:w.neither);
  button.append(node("span",outcome,"outcome"));
  button.setAttribute("aria-label",label.concat(outcome).join(", "));
  button.addEventListener("click",()=>choose(day,true));
  button.addEventListener("keydown",e=>{
    const i=days.indexOf(day);
    const to={ArrowLeft:i-1,ArrowUp:i-1,ArrowDown:i+1,ArrowRight:i+1,Home:0,End:days.length-1};
    if(!Object.hasOwn(to,e.key)) return;
    e.preventDefault();
    const next=days[(to[e.key]+days.length)%days.length];
    choose(next,true);
    get("d-"+next).focus();
  });
  return button;
}

function marker(s,peer) {
  if(!s.valid) return w.invalid;
  if(peer) return s.peer_damaged?w.damaged:"";
  const labels=[];
  if(s.automatic) labels.push(w.automatic);
  if(s.reverted) labels.push(w.reverted);
  if(s.repaired) labels.push(s.supported?w.confirmed:w.unsupported);
  if(s.damaged) labels.push(w.damaged);
  return labels.join(" · ");
}

function receipt(s,person,peer) {
  const td=node("td");
  const ok=peer?s.peer_correct:s.correct;
  const [,,value]=s.deliveries.find(row=>row[0]===person);
  const time=n=>String(n).padStart(2,"0");
  const shown=typeof value==="number"?time(Math.floor(value/60))+":"+time(value%60):value;
  td.append(node("b",(ok?"✓ ":"× ")+shown,ok?"ok":"miss"));
  td.append(node("small",s.before[person]+" → "+s.after[person]));
  const note=marker(s,peer);
  if(note) td.append(node("small",note));
  return td;
}

function choose(day,write) {
  selected=day;
  const pair=pairs[picker.value];
  const [a,b]=jobs(pair,day);
  for(const d of days) get("d-"+d).setAttribute("aria-pressed",String(d===day));
  get("date").textContent=date(day)+" · "+w.details;
  const notes=[];
  if(day===7) notes.push(format("changedPeer",{peer:pair.peer,value:a.authorized[pair.peer]}));
  if(day===14 && sync!=="none") notes.push(format(sync==="opening"?"synced":"synced_earlier",{person:pair.person}));
  if(day===receiptDay) notes.push(w.confirmation);
  get("event").textContent=notes.length?notes.join(" "):w.quiet;
  get("jobs").replaceChildren();
  for(const person of [pair.person,pair.peer]){
    const label=node("th",person);
    label.scope="row";
    label.append(node("small",format("authorized",{value:a.authorized[person]})));
    const row=get("jobs").insertRow();
    row.append(label,...[a,b].map(s=>receipt(s,person,person===pair.peer)));
  }
  get("format").textContent=pair.service==="invoices"?w.cabinet:w.queue;
  get("rows").textContent=arms.map((arm,i)=>w[arm]+"\n"+[a,b][i].deliveries.map(
      row=>JSON.stringify(row)).join("\n")).join("\n\n");
  if(write) save();
}

function show(write) {
  const n=picker.options.length;
  picker.disabled=!n;
  get("prev").disabled=get("next").disabled=n<2;
  get("position").textContent=(picker.selectedIndex+1)+" / "+n;
  get("detail").hidden=!n;
  get("empty").hidden=Boolean(n);
  if(n) {
    const pair=pairs[picker.value];
    const p=pair.person;
    get("focus").textContent=format("focus",{service:w[pair.service],person:p,target:pair.target[p]});
    get("opening").textContent=w[pair.kind];
    get("opening").className=pair.kind==="damage"?"miss":pair.kind==="benefit"?"ok":"";
    get("baseline").textContent=(pair.released?"":w.paused+" ")+format("saved",{
       initial:pair.initial[p],installed:pair.installed[p],peer:pair.peer,other:pair.installed[pair.peer]});
    get("timeline").replaceChildren(...days.map(d=>dayButton(pair,d)));
    choose(selected,false);
  }
  if(write) save();
}

function refresh(key,write=true) {
  for(const f of filters) get("f-"+f).setAttribute("aria-pressed",String(f===filter));
  const list=filter==="all"?keys:keys.filter(k=>pairs[k].flags.includes(filter));
  picker.replaceChildren(...list.map(k=>{
    const p=pairs[k];
    return new Option([p.person,w[p.service],k].join(" · "),k);
  }));
  if(list.includes(key)) picker.value=key;
  else if(list.includes(defaultCase)) picker.value=defaultCase;
  show(write);
}

function followLink() {
  const params=new URLSearchParams(location.hash.slice(1));
  const day=Number(params.get("day"));
  selected=days.includes(day)?day:14;
  filter=filters.includes(params.get("filter"))?params.get("filter"):"all";
  refresh(params.get("case") || defaultCase,false);
}

function next(delta) {
  const n=picker.options.length;
  if(!n) return;
  picker.selectedIndex=(picker.selectedIndex+delta+n)%n;
  show(true);
}

for(const f of filters) {
  const button=node("button",w[f]);
  button.type="button";
  button.id="f-"+f;
  button.append(node("b",counts[f]));
  button.addEventListener("click",()=>{filter=f;refresh(picker.value || defaultCase);});
  get("filters").append(button);
}
picker.addEventListener("change",()=>show(true));
get("prev").addEventListener("click",()=>next(-1));
get("next").addEventListener("click",()=>next(1));
window.addEventListener("hashchange",followLink);

get("coverage").textContent=format("coverage",{bases,pairs:summary.pairs,jobs:summary.jobs_per_arm});
for(const [key,value,cls] of [
  ["openingResult",summary.opening_damage],["helpful",summary.opening_benefit],
  ["lostCount",summary.lost_jobs,"loss"],["gainCount",summary.gained_jobs,"gain"],
  ["neitherCount",summary.both_wrong],["returnCount",summary.recurrence+" / "+summary.supported_repair]
]) {
  const cell=node("div");
  cell.append(node("dt",w[key]),node("dd",value,cls));
  get("counts").append(cell);
}
followLink();
get("report").hidden=false;
"""

if __name__ == "__main__":
    main()
