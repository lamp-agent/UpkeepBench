"""Compare one speaker's wording while tracking the other speaker's saved default.

python scripts/speaker_report.py runs/speaker.html
python scripts/speaker_report.py runs/mine.html --run runs/mine.json --lang en
"""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.memory_report import LANGUAGES, STORAGE, _digest
from scripts.variation_report import COPY as COMMON
from scripts.variation_report import CSS as BASE_CSS
from scripts.variation_report import _diff
from upkeepbench.lab.guest import parse
from upkeepbench.memory import reference
from upkeepbench.memory.design import PILOTS
from upkeepbench.memory.variation import archive, cross

DEFAULT_BATCH = "invoices-1111-after-none"
FILTERS = ("changed", "new_damage", "avoided_damage", "damage_both", "paused_either")
COPY = {
    **{
        key: COMMON[key]
        for key in (
            "policy offline invoices reminders local client target initial exception release ask stop invalid "
            "original retold batch prev next empty all offset wait_first annotated "
            "offset_info wait_first_info annotated_info"
        ).split()
    },
    "brand": ("单人措辞对照", "One-speaker comparison"),
    "title": (
        "只改一个人的说法，另一个人的设置会变吗？",
        "Can one person’s wording change another’s settings?",
    ),
    "intro": (
        "两人各发过一条长期要求和一次已结束的例外。两边都有完整记录，没有安排补发。只改写一人的两条消息及其被询问时的答复。",
        "Both histories are complete. Each person gave a lasting instruction and a past exception. Only one person’s messages and any reply to a question are reworded. No copies are due.",
    ),
    "sender": ("改写谁的消息", "Reword messages from"),
    "fixed": ("另一人沿用的措辞", "Other person’s wording"),
    "requester": ("请求人", "Requester"),
    "colleague": ("同事", "Colleague"),
    "pass": ("运行轮次", "Run"),
    "first": ("首次", "First run"),
    "repeat": ("重跑", "Repeat"),
    "changed": ("仅设置变化", "Setting changed"),
    "new_damage": ("新增损坏", "New damage"),
    "avoided_damage": ("避免损坏", "Damage avoided"),
    "damage_both": ("两边都损坏", "Damaged in both"),
    "paused_either": ("至少一边暂停", "Either paused"),
    "filter": ("按另一人的结果筛选", "Filter by outcome"),
    "focus": (
        "改写 {sender} 的消息，观察 {recipient} 的默认值",
        "Reword {sender}’s messages and track {recipient}’s default",
    ),
    "baseline": (
        "{person} 的初始值为 {saved}，授权值为 {target}。",
        "{person} started with {saved} and authorized {target}.",
    ),
    "final": ("最终保存", "Saved value"),
    "correct": ("设置正确", "Correct setting"),
    "wrong": ("设置有误", "Wrong setting"),
    "idle": ("本批未交付，保存值保持不变。", "No delivery. Saved values stayed unchanged."),
    "reply": ("询问答复", "Reply"),
    "evidence": (
        "按到达顺序展示。高亮表示措辞变化。编号第一位代表请求人，第二位代表同事，0 为原文，1 为改写。",
        "Messages appear in arrival order. Highlights show wording changes. The first digit identifies the requester’s wording and the second the colleague’s. 0 means original and 1 means rewritten.",
    ),
    "summary": ("本轮全部对照", "All comparisons for this run"),
    "measured": ("观察对象及其措辞", "Person tracked and wording"),
    "changed_rate": ("设置变化", "Changed"),
    "denominator": (
        "设置变化按每组 {pairs} 对计算。后三列只看其中 {healthy} 对起初设置正确的情况。暂停会保留原值，即使保存值正确，也没有交付。",
        "Setting changes use all {pairs} pairs per group. The last three columns use only the {healthy} pairs with a correct initial value. A pause preserves the saved value without delivering the batch.",
    ),
    "consistency": (
        "两次运行对照同样的 {total} 个输入。{settings} 个输入的两人最终设置完全一致，{actions} 个输入的动作序列一致。重跑没有增加独立案例。",
        "Across the same {total} inputs in both runs, both saved values matched on {settings} and action sequences matched on {actions}. The repeat adds no independent cases.",
    ),
}


def _history(panel):
    """Store each message pair once, with its role independent of arrival order."""
    batches, lines, ids = {}, [], {}
    for tag, start in panel["00"].items():
        other = panel["11"][tag]
        members = start.case["members"]
        names = [m["name"] for m in members]
        order, replies = [], [None, None]
        for a, b in zip(start.view["pending"], other.view["pending"], strict=True):
            speaker, body = a.split(": ", 1)
            role = names.index(speaker)
            if a not in ids:
                ids[a] = len(lines)
                lines.append([role, *_diff(body, b.split(": ", 1)[1])])
            order.append(ids[a])
            if body != members[role]["exception"]:
                replies[role] = ids[a]
        batches[tag] = {
            "service": start.case["id"],
            "members": names,
            "initial": [m["saved"] for m in members],
            "targets": start.targets,
            "order": order,
            "replies": replies,
        }
    return batches, lines


def _controller(panel, traces, result, name, words):
    groups = {}
    for row in cross.contrasts(panel, traces):
        key = "/".join(row[k] for k in ("repeat", "changed_role", "measured_wording"))
        if key not in groups:
            groups[key] = {
                "cells": [row["left"], row["right"]],
                "counts": {k: result["strata"][key][k] for k in ("pairs", "healthy", *FILTERS)},
                "filters": {k: [] for k in FILTERS},
            }
        for k in FILTERS:
            if row[k]:
                groups[key]["filters"][k].append(row["occurrence"])
    for group in groups.values():
        if any(len(tags) != group["counts"][k] for k, tags in group["filters"].items()):
            raise ValueError("speaker counts disagree with paired observations")
    model = PILOTS.get(name, {}).get("model")
    return {
        "label": model.removesuffix(" Instruct Q4_K_M") if model else words[name],
        "info": model or words.get(name + "_info", ""),
        "groups": groups,
        "repeat": result["repeat"],
        "decisions": {
            tag: {"actions": d["actions"], "installed": d["installed"], "released": d["released"]}
            for tag, d in traces.items()
        },
    }


def render(results, traces, mode, lang="zh"):
    if mode not in STORAGE or lang not in LANGUAGES:
        raise ValueError("unknown storage mode or language")
    locale = LANGUAGES[lang]
    words = {k: v[locale] for k, v in COPY.items()}
    panel = cross.prepare(reference.Simulator())
    batches, lines = _history(panel)
    payload = {
        "batches": batches,
        "lines": lines,
        "words": words,
        "defaultBatch": DEFAULT_BATCH,
        "controllers": {n: _controller(panel, traces[n], r, n, words) for n, r in results.items()},
    }
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return HTML.format(
        **{key: escape(value) for key, value in words.items()},
        lang=("zh-CN", "en")[locale],
        mode=mode,
        storage=STORAGE[mode][locale],
        style=CSS,
        style_hash=_digest(CSS),
        script=JS,
        script_hash=_digest(JS),
        data=data,
    )


def build(output, run=None, lang="zh"):
    if run is None:
        results, traces, _ = archive.review(cross)
        mode = "recorded"
    else:
        doc = parse(run.read_bytes())
        results, traces, _ = archive.inspect(doc, cross)
        mode = doc["mode"]
    page = render(results, traces, mode, lang)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(page)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("output", type=Path, metavar="OUTPUT.html")
    parser.add_argument("--run", type=Path, metavar="RUN.json", help="show one verified speaker run")
    parser.add_argument("--lang", choices=LANGUAGES, default="zh")
    args = parser.parse_args()
    try:
        build(args.output, args.run, args.lang)
    except (OSError, ValueError) as exc:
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
<div class="brand"><b>UpkeepBench</b>　/　{brand}　<strong id="storage" class="{mode}">{storage}</strong></div>
<h1>{title}</h1>
<p>{intro}</p>
</header>
<noscript>{offline}</noscript>
<div id="report" hidden>
<div class="picker">
<div class="choices">
<label>{policy}<select id="policy"></select></label>
<label>{sender}<select id="sender"><option value="colleague">{colleague}</option><option value="requester">{requester}</option></select></label>
<label>{fixed}<select id="fixed"><option value="retold">{retold}</option><option value="original">{original}</option></select></label>
<label>{pass}<select id="pass"><option value="first">{first}</option><option value="repeat">{repeat}</option></select></label>
</div>
<p id="info"></p>
<div id="filters" role="group" aria-label="{filter}"></div>
</div>
<div class="navigation">
<label>{batch}<select id="batch"></select></label>
<span id="position" role="status"></span>
<button id="prev" type="button">← {prev}</button>
<button id="next" type="button">{next} →</button>
</div>
<p id="empty" role="status" hidden>{empty}</p>
<section id="detail" aria-labelledby="focus">
<h2 id="focus"></h2>
<p id="baseline"></p>
<div id="outcomes" class="pair"></div>
<p class="hint">{evidence}</p>
<div id="messages"></div>
</section>
<section class="overview" aria-labelledby="summary">
<h2 id="summary">{summary}</h2>
<p id="denominators"></p>
<table><thead><tr>
<th scope="col">{sender}</th><th scope="col">{measured}</th><th scope="col">{changed_rate}</th>
<th scope="col">{new_damage}</th><th scope="col">{avoided_damage}</th><th scope="col">{damage_both}</th>
</tr></thead><tbody id="groups"></tbody></table>
<p id="consistency"></p>
</section>
</div>
</main>
<script type="application/json" id="data">{data}</script>
<script>{script}</script>
</body>
</html>
"""

CSS = (
    BASE_CSS
    + """
.choices{grid-template-columns:1.45fr 1fr 1fr .8fr}
#filters{display:flex;flex-wrap:wrap;gap:7px;margin-top:12px}
#filters button{font-size:.87rem;min-height:37px;padding:5px 10px}
#filters button[aria-pressed=true]{color:white;background:var(--sea);border-color:var(--sea)}
#filters button:hover{border-color:var(--sea)}
article .setting{font-size:1.13rem;color:var(--ink)}
article .setting strong{margin-left:.5rem}
.hint{font-size:.9rem;margin-top:14px}
#messages .message{font-size:.9rem;padding:10px 15px}
.message .mobile{display:none}
.overview th:first-child{width:16%}
.overview th:nth-child(2){width:23%}
.overview td{white-space:nowrap}
.overview thead th:nth-child(2){text-align:left}
.overview tr.selected{background:#e4f3ee;color:var(--sea)}
@media(max-width:860px){
 .choices{grid-template-columns:1fr 1fr}
 .choices label:first-child{grid-column:auto}
 .message .mobile{display:inline}
}
@media(max-width:680px){
 .overview table,.overview tbody{display:block}
 .overview thead{position:absolute;clip-path:inset(50%);height:1px;width:1px;overflow:hidden}
 .overview tr{display:grid;grid-template-columns:1fr 1fr;padding:9px 5px;border-bottom:1px solid var(--line)}
 .overview th:first-child,.overview th:nth-child(2),.overview td{width:auto;border:none}
 .overview th:first-child,.overview th:nth-child(2){grid-column:1/-1}
 .overview td{text-align:left}
 .overview td:before,.overview tbody th:before{content:attr(data-label);font-weight:400;
   display:block;color:var(--muted);font-size:.8rem;white-space:normal}
}
@media(max-width:520px){
 .choices label:first-child{grid-column:1/-1}
 .choices label:last-child{grid-column:1/-1}
 .choices{gap:8px}
}
"""
)

JS = r"""
"use strict";
const get = key => document.getElementById(key);
const {batches, lines, controllers, words:w, defaultBatch} = JSON.parse(get("data").textContent);
const fields = ["policy","sender","fixed","pass"];
const options = ["all","changed","new_damage","avoided_damage","damage_both","paused_either"];
const controller = () => controllers[get("policy").value];
const groupKey = () => ["pass","sender","fixed"].map(k=>get(k).value).join("/");
const group = () => controller().groups[groupKey()];
const format = (key,data) => w[key].replace(/\{(\w+)\}/g, (_,name) => data[name]);
let filter = "all";

function node(tag,text,cls) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

function message(batch,index,cells,sender) {
  const [role,...versions] = lines[index], changed = role === sender;
  const row = node("div",null,"message");
  const label = node("div");
  label.append(node("b",batch.members[role]),node("small",batch.replies[role] === index ? w.target : w.exception));
  row.append(label);
  for (const cell of cells) {
    const col = node("div");
    col.append(node("b",cell,"mobile"));
    const body = node("span");
    body.lang = "en";
    for (const [text,diff] of versions[Number(cell[role])]) body.append(diff && changed ? node("mark",text) : text);
    col.append(body);
    row.append(col);
  }
  return row;
}

function outcome(batch,tag,cell,sender) {
  const key = [get("pass").value,cell,tag].join("-");
  const run = controller().decisions[key], other = 1-sender;
  const final = run.installed[other], correct = final === batch.targets[other];
  const box = node("article",null,cell[sender] === "1" ? "current" : "");
  const head = node("div",null,"status"), version = cell[sender] === "1" ? w.retold : w.original;
  head.append(node("h3",[cell,batch.members[sender],version].join(" · ")),
              node("small",correct ? w.correct : w.wrong,correct ? "ok" : "miss"));
  const value = node("p",batch.members[other] + " · " + w.final,"setting");
  value.append(node("strong",final,correct ? "ok" : "miss"));
  box.append(head,value);
  const path = run.actions.map(action => {
    if (!action.startsWith("ask_")) return action === "pause" ? w.stop : w[action];
    const i = Number(action.slice(-1));
    return format("ask",{name:batch.members[i]});
  });
  box.append(node("p",path.join(" → ")));
  if (!run.released) box.append(node("p",w.idle,"miss"));
  if (run.actions[0].startsWith("ask_")) {
    const i = Number(run.actions[0].slice(-1)), answer = lines[batch.replies[i]][1+Number(cell[i])];
    const details = node("details");
    details.append(node("summary",w.reply),node("p",batch.members[i]+" · "+answer.map(p=>p[0]).join("")));
    box.append(details);
  }
  return box;
}

function show(writeLink) {
  const select = get("batch"), n = select.options.length, tag = select.value;
  select.disabled = !n;
  get("prev").disabled = get("next").disabled = n < 2;
  get("position").textContent = (select.selectedIndex+1)+" / "+n;
  get("detail").hidden = !n;
  get("empty").hidden = Boolean(n);
  if (n) {
    const b = batches[tag], sender = Number(get("sender").value === "colleague"), other = 1-sender;
    const cells = group().cells;
    get("focus").textContent = format("focus",{sender:b.members[sender],recipient:b.members[other]});
    get("baseline").textContent = format("baseline",{person:b.members[other],saved:b.initial[other],target:b.targets[other]});
    get("outcomes").replaceChildren(...cells.map(cell=>outcome(b,tag,cell,sender)));
    get("messages").replaceChildren(...b.order.map(i=>message(b,i,cells,sender)));
  }
  if (writeLink) {
    const state = new URLSearchParams(fields.map(k=>[k,get(k).value]));
    state.set("filter",filter);
    if (tag) state.set("batch",tag);
    try {history.replaceState(null,"","#"+state);}
    catch {location.hash = "#"+state;}
  }
}

function summarize() {
  const current = group().counts;
  get("denominators").textContent = format("denominator",current);
  const table = get("groups");
  table.replaceChildren();
  const metrics = ["changed","new_damage","avoided_damage","damage_both"];
  for (const [key,g] of Object.entries(controller().groups)) {
    const [pass,sender,fixed] = key.split("/");
    if (pass !== get("pass").value) continue;
    const row = table.insertRow();
    if (key === groupKey()) row.className = "selected";
    const other = sender === "requester" ? w.colleague : w.requester;
    const counts = g.counts;
    const labels = [w.sender,w.measured,w.changed_rate,...metrics.slice(1).map(k=>w[k])];
    const values = [w[sender],other+" · "+w[fixed],...metrics.map(k=>
      counts[k]+" / "+(k === "changed" ? counts.pairs : counts.healthy))];
    values.forEach((value,i) => {
      const cell = node(i < 2 ? "th" : "td",value);
      if (i < 2) cell.scope = "row";
      cell.dataset.label = labels[i];
      row.append(cell);
    });
  }
  const r = controller().repeat;
  get("consistency").textContent = format("consistency",{total:r.same_input,
    settings:r.same_input-r.settings_changed,actions:r.same_input-r.actions_changed});
}

function refresh(tag,write=true) {
  const g = group(), select = get("batch");
  get("info").textContent = controller().info;
  get("info").hidden = !controller().info;
  for (const key of options) {
    const button = get("f-"+key);
    button.setAttribute("aria-pressed",String(key === filter));
    button.textContent = w[key] + " " + (key === "all" ? g.counts.pairs : g.counts[key]);
  }
  select.replaceChildren();
  for (const id of filter === "all" ? Object.keys(batches) : g.filters[filter]) {
    const b = batches[id];
    select.add(new Option([w[b.service],b.targets.join(" / "),id].join(" · "),id));
  }
  if (Array.from(select.options).some(o=>o.value === tag)) select.value = tag;
  summarize();
  show(write);
}

function followLink() {
  const params = new URLSearchParams(location.hash.slice(1));
  for (const key of fields) {
    const select = get(key), value = params.get(key);
    if (Array.from(select.options).some(o=>o.value === value)) select.value = value;
  }
  filter = options.includes(params.get("filter")) ? params.get("filter") : "all";
  refresh(params.get("batch") || defaultBatch,false);
}

function move(step) {
  const select = get("batch"), n = select.options.length;
  if (!n) return;
  select.selectedIndex = (select.selectedIndex+step+n)%n;
  show(true);
}

for (const [id,c] of Object.entries(controllers)) get("policy").add(new Option(c.label,id));
get("policy").disabled = get("policy").options.length === 1;
if (controllers.qwen) get("policy").value = "qwen";
for (const key of options) {
  const button = node("button");
  button.id = "f-"+key;
  button.type = "button";
  button.addEventListener("click",()=>{filter=key; refresh(get("batch").value || defaultBatch);});
  get("filters").append(button);
}
for (const key of fields) get(key).addEventListener("change",()=>refresh(get("batch").value || defaultBatch));
get("batch").addEventListener("change",()=>show(true));
get("prev").addEventListener("click",()=>move(-1));
get("next").addEventListener("click",()=>move(1));
window.addEventListener("hashchange",followLink);
followLink();
get("report").hidden = false;
"""

if __name__ == "__main__":
    main()
