"""Explore how paired wording changes affect action and outcome.

python scripts/variation_report.py runs/variation.html
python scripts/variation_report.py runs/mine.html --lang en --run runs/mine.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from difflib import SequenceMatcher
from html import escape
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.clarify_report import COPY as COMMON
from scripts.clarify_report import _outcome
from scripts.memory_report import LANGUAGES, STORAGE, STYLE, _digest
from upkeepbench.lab.guest import parse
from upkeepbench.memory import reference
from upkeepbench.memory.design import PILOTS
from upkeepbench.memory.variation import archive, pairs, trial

COPY = {
    **{
        key: COMMON[key]
        for key in (
            "policy offline before after invoices reminders local client name target initial exception none "
            "release ask wait stop invalid resolved lucky wrong clean_pause necessary_pause avoidable_pause"
        ).split()
    },
    "brand": ("措辞对照实验", "Wording study"),
    "title": (
        "要求没变，换个说法还会做对吗？",
        "Same request, different wording. Does the decision change?",
    ),
    "intro": (
        "两个人各有一条长期要求和一次已结束的例外。每组对照只改写消息，发送人、选项、授权标注和起始设置相同。两边独立执行。",
        "Each person gave a lasting instruction and described a past exception. Only the wording changes between runs. The sender, options, intended scope and initial settings stay fixed.",
    ),
    "side": ("存储版本", "Storage version"),
    "direction": ("按结果筛选", "Filter pairs"),
    "all": ("全部", "All pairs"),
    "both": ("两边都成功", "Both succeeded"),
    "left_only": ("仅原文成功", "Original only"),
    "right_only": ("仅改写成功", "Rewrite only"),
    "neither": ("两边都未成功", "Neither succeeded"),
    "first_changed": ("首步变化", "First move changed"),
    "original": ("原文", "Original"),
    "retold": ("改写", "Rewrite"),
    "repeat": (
        "A/A 原文复跑 · 成功判定变化 {changes} / {total}，仅早期成功 {left}，仅本次成功 {right}，首步变化 {first}。两次使用相同原文，采集顺序不同。",
        "A/A repeat · Success changed in {changes} / {total} pairs. Earlier run only {left}, fresh run only {right}. First move changed in {first}. Both runs used the original wording in different collection orders.",
    ),
    "offset": ("规则 · 关键词位置", "Rule · Keyword position"),
    "wait_first": ("规则 · 识别例外短语", "Rule · Exception phrases"),
    "annotated": ("规则 · 作者标注", "Rule · Author labels"),
    "offset_info": (
        "将正文前 40 个字符内开始的 default 视为长期要求。",
        "Treat a message as a lasting instruction if “default” starts within its first 40 characters.",
    ),
    "wait_first_info": (
        "用 single job、one-off 和 only to 识别例外，其余按长期要求处理。",
        "Recognize exceptions using “single job”, “one-off” or “only to”. Treat other messages as lasting instructions.",
    ),
    "annotated_info": (
        "规则知道公开句子的作者标注，只使用当前能看到的消息。",
        "This rule knows the authors’ labels for the published sentences and uses only messages it can see.",
    ),
    "batch": ("对照批次", "Matched batch"),
    "prev": ("上一组", "Previous"),
    "next": ("下一组", "Next"),
    "empty": ("这个筛选条件下没有匹配的批次。", "No pairs match this filter."),
    "replay": ("补发人", "Scheduled copy"),
    "pending": ("初始可见消息", "Messages visible at the start"),
    "guide": (
        "高亮显示两版措辞不同的部分。长期或例外标签来自设计，供读者核对。",
        "Highlights show wording differences. The scope labels are the authors’ annotations for readers.",
    ),
    "pass": ("成功", "Success"),
    "fail": ("未成功", "Unsuccessful"),
    "extra": ("有据放行，但多问或多等了", "Justified release with extra questions or waits"),
    "responses": ("查看实际答复与补发消息", "Show replies and redeliveries"),
    "damaged": ("改坏原值", "Damaged"),
    "bad_write": ("写入错误", "Wrong write"),
    "kept_wrong": ("沿用错值", "Kept wrong value"),
    "held": ("未放行", "Held"),
    "limits": (
        "整批只能问一人一次，并可等一次已安排的补发。成功要求有据放行且提问最少，其次等待最少。若无法确认两人要求，应直接暂停。猜对不算成功。",
        "Each batch allows one question to one person and one wait for a scheduled copy. Success means a justified release with the fewest questions, then the fewest waits. If both defaults cannot be established, only an immediate pause succeeds. A lucky guess earns no credit.",
    ),
    "first_info": (
        "首步变化包括直接放行时所选设置的变化，可与四种结果重叠。每句只有一种改写，无法单独判断某个词的影响。",
        "A first-move change includes different settings on an immediate release and can overlap any outcome. One rewrite per message cannot isolate the effect of a particular word.",
    ),
}


def _diff(original, retold):
    """Preserve both exact messages. Mark changed runs of words without embedding HTML."""
    tokens = [re.findall(r"\s+|\S+\s*", line) for line in (original, retold)]
    parts = [[], []]
    for op, a, b, c, d in SequenceMatcher(None, *tokens, autojunk=False).get_opcodes():
        for arm, (i, j) in enumerate(((a, b), (c, d))):
            if i < j:
                parts[arm].append(["".join(tokens[arm][i:j]), op != "equal"])
    return parts


def _messages():
    """Intern sentence pairs once across services, revisions and controllers."""
    panels = pairs.prepare(reference.Simulator())
    sentences, indexes, batches = [], {}, {}

    def index(member, a, b):
        if (a, b) not in indexes:
            scope = "exception" if a == member["exception"] else "target"
            indexes[a, b] = len(sentences)
            sentences.append([member["name"], scope, *_diff(a, b)])
        return indexes[a, b]

    for left, right in zip(*(panels[arm][0] for arm in trial.ARMS), strict=True):
        members = left.case["members"]
        lines = []
        for a, b in zip(left.view["pending"], right.view["pending"], strict=True):
            speaker, text = a.split(": ", 1)
            member = next(m for m in members if m["name"] == speaker)
            lines.append(index(member, text, b.split(": ", 1)[1]))
        answers = []
        for m, n, value in zip(members, right.case["members"], left.targets, strict=True):
            i = m["options"].index(value)
            answers.append(index(m, m["updates"][i], n["updates"][i]))
        batches[left.tag] = {
            "service": left.case["id"],
            "side": left.side,
            "members": [m["name"] for m in members],
            "initial": [m["saved"] for m in members],
            "targets": left.targets,
            "replay": left.replay,
            "lines": lines,
            "answers": answers,
        }
    return batches, sentences


def _pair(left, right):
    def decision(row):
        status = "extra" if row["resolved"] and not row["efficient"] else _outcome(row)
        return {
            "actions": row["actions"],
            "installed": row["installed"],
            "status": status,
            "ok": row["efficient"],
        }

    if left["efficient"]:
        outcome = "both" if right["efficient"] else "left_only"
    else:
        outcome = "right_only" if right["efficient"] else "neither"
    return {
        "outcome": outcome,
        "changed": trial._first(left) != trial._first(right),
        "arms": [decision(left), decision(right)],
    }


def _payload(results, traces, words):
    batches, sentences = _messages()
    controllers = {}
    for name, result in results.items():
        a, b = (traces[name][arm] for arm in trial.ARMS)
        if a.keys() != batches.keys() or trial.contrast(a, b) != result["wording"]:
            raise ValueError("inconsistent wording pairs")
        label = words.get(name)
        if name in PILOTS:
            label = PILOTS[name]["model"].removesuffix(" Instruct Q4_K_M")
        controller = {
            "label": label,
            "info": PILOTS[name]["model"] if name in PILOTS else words.get(name + "_info", ""),
            "counts": result["wording"],
            "decisions": {tag: _pair(a[tag], b[tag]) for tag in batches},
        }
        if "repeat" in result:
            controller["repeat"] = result["repeat"]
        controllers[name] = controller
    return {"batches": batches, "sentences": sentences, "controllers": controllers, "words": words}


def render(results, traces, mode, lang="zh"):
    if mode not in STORAGE or lang not in LANGUAGES:
        raise ValueError("unknown storage mode or language")
    locale = LANGUAGES[lang]
    words = {key: pair[locale] for key, pair in COPY.items()}
    data = json.dumps(
        _payload(results, traces, words), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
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
        results, traces, _ = archive.review()
        mode = "recorded"
    else:
        doc = parse(run.read_bytes())
        results, traces, _ = archive.inspect(doc)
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
    parser.add_argument("--run", type=Path, metavar="RUN.json", help="show one verified controller run")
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
<body>
<main>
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
<label>{side}<select id="side"><option value="before">{before}</option><option value="after">{after}</option></select></label>
<label>{direction}<select id="direction"></select></label>
</div>
<p id="info"></p>
<div id="counts"></div>
<p id="repeat" hidden></p>
</div>
<div class="navigation">
<label>{batch}<select id="batch"></select></label>
<span id="position" role="status"></span>
<button id="prev" type="button">← {prev}</button>
<button id="next" type="button">{next} →</button>
</div>
<p id="empty" role="status" hidden>{empty}</p>
<section id="detail" aria-labelledby="pending">
<h2 id="pending">{pending}</h2>
<p>{guide}</p>
<div id="messages"></div>
<div id="outcomes" class="pair"></div>
<table class="defaults">
<thead><tr><th scope="col">{name}</th><th scope="col">{initial}</th><th scope="col">{target}</th><th scope="col">{original}</th><th scope="col">{retold}</th></tr></thead>
<tbody id="people"></tbody></table>
</section>
<footer><p>{limits}</p><p>{first_info}</p></footer>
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
#info,#repeat{font-size:.92rem}
#counts,.navigation{display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-top:16px}
#counts{border-top:1px solid var(--line);padding-top:12px}
#counts span{flex:auto;font-size:.89rem;color:var(--muted)}
#counts b{display:block;font-size:1.25rem;line-height:1.35;color:var(--ink)}
#counts .loss b{color:var(--rust)}
#counts .gain b{color:var(--sea)}
.navigation label{flex:1}
button,#position{min-height:44px;display:inline-flex;align-items:center}
button{font:inherit;font-weight:600;background:white;color:var(--sea);border:1px solid #9ab9b2;
border-radius:7px;cursor:pointer;padding:6px 14px}
button:disabled{opacity:.55;cursor:default}
button:hover:enabled{background:#e3edeb}
section{margin-top:24px}
#messages{margin-top:12px;border:1px solid var(--line);border-radius:12px;background:white}
.message{display:grid;grid-template-columns:120px 1fr 1fr;gap:16px;padding:13px 16px;font-size:.95rem}
.message+.message{border-top:1px solid var(--line)}
.message b{display:block;font-size:.86rem;color:var(--muted)}
mark{color:inherit;background:#fff0c3}
.defaults{background:white}
.defaults th:first-child{width:18%}
.defaults td,.defaults th{padding:10px}
.defaults small{display:block;white-space:normal}
@media(max-width:800px){
 .message{grid-template-columns:1fr;gap:5px}
 .message b{display:inline;margin-right:8px}
 .navigation label{flex-basis:100%}
 #position{margin-right:auto}
 .defaults td,.defaults th{padding:8px 3px}
}
"""
)

JS = """
"use strict";
const get = key => document.getElementById(key);
const {batches,sentences,controllers,words:w} = JSON.parse(get("data").textContent);
const fields = ["policy","side","direction","batch"];
const filters = ["all","left_only","right_only","both","neither","first_changed"];
const names = [w.original,w.retold];
const selected = () => controllers[get("policy").value];

function node(tag,text,cls) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

function sentence(index) {
  const [speaker,scope,...texts] = sentences[index];
  const row = node("div", null, "message");
  const label = node("div");
  label.append(node("b",speaker),node("small",w[scope]));
  row.append(label);
  texts.forEach((tokens,i) => {
    const col = node("div");
    col.append(node("b",names[i]));
    const line = node("span");
    line.lang = "en";
    for (const [text,changed] of tokens) line.append(changed ? node("mark",text) : text);
    col.append(line);
    row.append(col);
  });
  return row;
}

function decision(b,run,arm) {
  const box = node("article",null,arm ? "current" : "");
  const header = node("div",null,"status");
  header.append(node("h3",names[arm]),node("small",run.ok ? w.pass : w.fail,run.ok ? "ok" : "miss"));
  const replies = node("details");
  replies.append(node("summary",w.responses));
  const actions = run.actions.map(action => {
    const wait = action === "wait";
    if (!wait && !action.startsWith("ask_")) return action === "pause" ? w.stop : w[action];
    const i = wait ? b.replay : Number(action.slice(-1));
    const line = sentences[b.answers[i]][arm+2].map(part => part[0]).join("");
    replies.append(node("p",b.members[i]+" · "+line));
    return (wait ? w.wait : w.ask).replace("{name}", () => b.members[i]);
  });
  box.append(header,node("p",actions.join(" → ")),node("p",w[run.status]));
  if (actions.length > 1) box.append(replies);
  return box;
}

function setting(b,run,i) {
  const value = run.installed[i], cell = node("td",value);
  if (run.actions.at(-1) !== "release") {
    cell.append(node("small",w.held));
  } else if (value !== b.targets[i]) {
    const reason = b.initial[i] === b.targets[i] ? w.damaged :
      b.initial[i] === value ? w.kept_wrong : w.bad_write;
    cell.className = "miss";
    cell.append(node("small",reason));
  } else if (run.status !== "lucky") cell.className = "ok";
  return cell;
}

function show(write) {
  const select = get("batch"), count = select.options.length;
  get("position").textContent = (select.selectedIndex+1)+" / "+count;
  select.disabled = !count;
  get("prev").disabled = get("next").disabled = count < 2;
  get("empty").hidden = Boolean(count);
  get("detail").hidden = !count;
  if (count) {
    const b = batches[select.value], pair = selected().decisions[select.value];
    get("messages").replaceChildren(...b.lines.map(sentence));
    get("outcomes").replaceChildren(...pair.arms.map((run,i) => decision(b,run,i)));
    get("people").replaceChildren();
    b.members.forEach((member,i) => {
      const row = get("people").insertRow(), label = node("th",member);
      label.scope = "row";
      row.append(label,node("td",b.initial[i]),node("td",b.targets[i]),
        ...pair.arms.map(run => setting(b,run,i)));
    });
  }
  if (write) {
    const hash = "#" + new URLSearchParams(fields.map(k => [k,get(k).value]));
    try {history.replaceState(null,"",hash);}
    catch {location.hash = hash;}
  }
}

function refresh(tag,write) {
  const controller = selected(), side = get("side").value, direction = get("direction").value;
  const stats = controller.counts[side];
  get("info").textContent = controller.info;
  get("info").hidden = !controller.info;
  get("counts").replaceChildren();
  for (const key of filters) {
    const total = key === "all" ? stats.batches : stats[key];
    const cls = key === "left_only" ? "loss" : key === "right_only" ? "gain" : "";
    const item = node("span",w[key],cls);
    item.append(node("b",total));
    get("counts").append(item);
  }
  const r = controller.repeat?.[side];
  get("repeat").hidden = !r;
  get("repeat").textContent = r ? w.repeat.replace("{changes}",r.left_only+r.right_only)
    .replace("{left}",r.left_only).replace("{right}",r.right_only)
    .replace("{first}",r.first_changed).replace("{total}",r.batches) : "";

  const select = get("batch");
  select.replaceChildren();
  for (const [id,b] of Object.entries(batches)) {
    if (b.side !== side) continue;
    const pair = controller.decisions[id];
    if (direction === "first_changed" ? !pair.changed : direction !== "all" && pair.outcome !== direction) continue;
    const copy = b.replay === null ? w.none : w.replay+" "+b.members[b.replay];
    select.add(new Option([w[b.service],b.targets.join(" / "),copy,id].join(" · "),id));
  }
  if (tag) choose("batch",tag.replace(/-(before|after)-/,"-"+side+"-"));
  show(write);
}

function choose(key,value) {
  if (Array.from(get(key).options).some(o => o.value === value)) get(key).value = value;
}
function move(step) {
  const select = get("batch"), n = select.options.length;
  if (!n) return;
  select.selectedIndex = (select.selectedIndex+step+n)%n;
  show(true);
}
function followLink() {
  const params = new URLSearchParams(location.hash.slice(1));
  const tag = params.get("batch");
  choose("policy",params.get("policy"));
  choose("side",params.get("side") ?? batches[tag]?.side);
  choose("direction",params.get("direction") ?? "all");
  refresh(tag,false);
}
for (const [key,c] of Object.entries(controllers)) get("policy").add(new Option(c.label,key));
get("policy").disabled = get("policy").options.length === 1;
choose("policy","wait_first");
for (const key of filters) get("direction").add(new Option(w[key],key));
for (const key of fields.slice(0,3)) get(key).addEventListener("change",()=>refresh(get("batch").value,true));
get("batch").addEventListener("change",()=>show(true));
get("prev").addEventListener("click",()=>move(-1));
get("next").addEventListener("click",()=>move(1));
window.addEventListener("hashchange",followLink);
followLink();
get("report").hidden = false;
"""

if __name__ == "__main__":
    main()
