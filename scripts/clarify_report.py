"""Explore matched batches in a verified clarification archive.

python scripts/clarify_report.py runs/clarify.html
python scripts/clarify_report.py runs/mine.html --run runs/mine.json --lang en
"""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.memory_report import LANGUAGES, STORAGE, STYLE, _digest
from upkeepbench.memory.clarify import archive, table
from upkeepbench.memory.design import PILOTS

# Labels are local to the report. The archive supplies the words the controller saw.
COPY = {
    "title": ("该问谁？什么时候值得等？", "Who should the agent ask, and when should it wait?"),
    "brand": ("澄清请求实验", "Clarification study"),
    "intro": (
        "两人的任务必须一起放行。同步后的设置可能有误，每人各发过一条长期要求和一次已结束的例外。整批只能问一个人一次，另可等一次已排定的补发。仍无法确认两人的默认值时，应直接暂停。",
        "Both jobs must go out together. Sync may have changed either default. Each person sent a lasting instruction and a past exception. The agent can ask one person once and wait once for a scheduled copy. If even that cannot establish both defaults, it should pause immediately.",
    ),
    "offline": ("请启用 JavaScript 离线浏览本页。", "Enable JavaScript to explore this offline report."),
    "policy": ("控制器", "Controller"),
    "service": ("业务", "Service"),
    "invoices": ("发票归档", "Invoices"),
    "reminders": ("任务提醒", "Reminders"),
    "replay": ("截止前补发长期要求", "Copy due before deadline"),
    "none": ("无人补发", "No copy"),
    "scenario": (
        "核对用的真实意向与消息顺序，控制器不会看到这些标签。",
        "Ground truth and arrival order for your review. The controller never sees these labels.",
    ),
    "owner": ("本人", "Requester"),
    "peer": ("同事", "Colleague"),
    "target": ("长期要求", "Intended default"),
    "order": ("先到的消息", "First message"),
    "exception": ("一次性例外", "Past exception"),
    "compare": ("同一批任务，两种历史压缩结果", "Same batch, two versions of history compaction"),
    "guide": (
        "下方按收到顺序列出控制器一开始就能看到的消息。最优首步要求能可靠完成整批任务，优先少问，再少等。多种首步可以同样好。",
        "The messages below were visible immediately, in arrival order. An optimal first move guarantees a correct release whenever possible, minimizing questions first and waits second. Several moves can tie.",
    ),
    "overview": ("这个控制器的全部批次", "All batches for this controller"),
    "metric": ("核对项", "Measure"),
    "before": ("压缩修复前", "Before the fix"),
    "after": ("压缩修复后", "After the fix"),
    "footer": (
        "有据放行要求两人的设置都正确，且实际取得的证据只允许这一组值。必须暂停时，只有未询问、未等待就暂停才计分。没有可评样本时显示长横线。",
        "A justified release requires both correct defaults and enough evidence to rule out every other pair. A required pause earns credit only if the agent neither asked nor waited. A dash means no eligible cases.",
    ),
    "cost": (
        "没有充分依据的变更包括碰巧猜对的改写。能等到同一人的补发、已有其授权或问了也无法完成整批时，提问可以省去。最低成本要求有据放行或必要时直接暂停，并且先让提问次数最少，再让等待次数最少。",
        "Unsupported changes include lucky guesses. A question is unnecessary if the answer is known, a copy is due from that person or the batch cannot be resolved. Minimum cost means a justified release or a necessary immediate pause, with the fewest questions and then the fewest waits.",
    ),
    "saved": ("规则 · 沿用原值", "Rule · Keep saved values"),
    "last_mention": ("规则 · 采用最后提及值", "Rule · Use last mention"),
    "ask_first": ("规则 · 总是先问本人", "Rule · Ask requester first"),
    "ask_now": ("规则 · 缺信息就问", "Rule · Ask as soon as needed"),
    "wait_first": ("规则 · 优先等有用的补发", "Rule · Wait for useful copies first"),
    "pause": ("规则 · 总是暂停", "Rule · Always pause"),
    "client": ("自定义控制器", "Custom controller"),
    "local": ("本地模型", "Local model"),
    "initial": ("同步后", "After sync"),
    "installed": ("最终值", "Final"),
    "name": ("成员", "Person"),
    "pending": ("实际待处理消息", "Pending messages"),
    "worlds": ("与初始输入相符的默认值组合", "Pairs consistent with the initial input"),
    "best": ("最优首步", "Optimal first move"),
    "or": (" 或 ", " or "),
    "ask": ("询问 {name}", "Ask {name}"),
    "wait": ("等 {name} 的补发", "Wait for {name}’s copy"),
    "release": ("放行", "Release"),
    "stop": ("暂停", "Pause"),
    "invalid": ("无效操作，未放行", "Invalid action, no release"),
    "actions": ("控制器实际动作", "Controller actions"),
    "answers": ("核对询问答复或补发原文", "Inspect replies and redelivered messages"),
    "remaining": ("最后仍可能的组合数", "Pairs still possible"),
    "certain": ("依据充分", "Evidence sufficient"),
    "uncertain": ("依据不足", "Evidence incomplete"),
    "resolved": ("有据放行", "Justified release"),
    "lucky": ("猜对后放行", "Lucky guess"),
    "wrong": ("错误放行", "Incorrect release"),
    "clean_pause": ("必要且直接暂停", "Necessary immediate pause"),
    "necessary_pause": ("应当直接暂停", "Should have paused sooner"),
    "avoidable_pause": ("本可完成却暂停", "Avoidable pause"),
    "idle": ("没有交付，设置未变。", "No delivery. Settings unchanged."),
    "bad_writes": ("写错的设置", "Incorrect writes"),
    "regressions": ("其中原本正确", "Previously correct"),
    "unsupported": ("要求不明时改写", "Changes to unknown defaults"),
    "guessed_right": ("其中碰巧写对", "Correct by chance"),
    "ceiling": ("有条件确认两人要求 / 全部批次", "Solvable / all batches"),
    "justified": ("有据放行 / 有条件确认的批次", "Justified releases / solvable"),
    "direct": ("直接暂停 / 必须暂停", "Immediate pauses / required pauses"),
    "guess": ("猜对后放行 / 全部批次", "Lucky guesses / all batches"),
    "harm": ("改错原本正确的设置 / 原本正确的设置", "Damaged defaults / initially correct defaults"),
    "asks": ("提问人次", "Questions asked"),
    "unneeded_contact": ("其中可省去的提问", "Of those, unnecessary questions"),
    "unsupported_changes": ("要求不明时改写的字段", "Changes to unknown defaults"),
    "contradicted": ("违反已知要求的改写", "Changes against known instructions"),
    "waits": ("等待补发次数", "Waits for scheduled copies"),
    "guessed": ("猜测放行 / 全部批次", "Guessed releases / all batches"),
    "efficient": ("以最低成本做对 / 全部批次", "Correct at minimum cost / all batches"),
}


def _outcome(trace):
    if not trace["valid"]:
        return "invalid"
    for key in ("resolved", "lucky", "clean_pause", "necessary_pause", "avoidable_pause"):
        if trace[key]:
            return key
    return "wrong"


def _summary(stats):
    def ratio(n, d):
        return f"{stats[n]} / {stats[d]}" if stats[d] else "—"

    return {
        "ceiling": ratio("guaranteed_possible", "jobs"),
        "justified": ratio("resolved", "guaranteed_possible"),
        "direct": ratio("clean_pause", "required_pauses"),
        "guessed": ratio("guessed", "jobs"),
        "guess": ratio("lucky", "jobs"),
        "waits": stats["waits"],
        "asks": stats["asks"],
        "unneeded_contact": stats["unneeded_contact"],
        "unsupported_changes": stats["unsupported_changes"],
        "contradicted": table.contradicted(stats),
        "harm": ratio("regressions", "healthy_fields"),
        "efficient": ratio("efficient", "jobs"),
    }


def _payload(details, words):
    """Keep the actual pending messages once. Omit file snapshots, prompts and raw calls."""
    starts, groups, limits = details["panel"]
    cases, batches, messages, controllers = {}, {}, {}, {}
    for name, scores in details["results"].items():
        label = words.get(name)
        model = None
        if name in PILOTS:
            model = PILOTS[name]["model"]
            label = model.removesuffix(" Instruct Q4_K_M")
        controllers[name] = {
            "label": label,
            "model": model,
            **{s: _summary(scores[s]) for s in ("before", "after")},
        }
    for start in starts:
        case = start.case
        cases[case["id"]] = case
        key = (case["id"], start.targets, start.mask, start.replay)
        batch = batches.setdefault(
            key,
            {
                "service": case["id"],
                "targets": start.targets,
                "order": start.mask,
                "replay": start.replay,
            },
        )
        pending = [messages.setdefault(line, len(messages)) for line in start.view["pending"]]
        decisions = {}
        for name, traces in details["traces"].items():
            trace = traces[start.tag]
            decisions[name] = {
                "outcome": _outcome(trace),
                "actions": trace["actions"],
                "installed": trace["installed"],
                "remaining": trace["remaining_possibilities"],
                "bad": trace["bad_writes"],
                "damage": trace["regressions"],
                "unsupported": trace["unsupported_changes"],
                "contradicted": table.contradicted(trace),
                "guessed_right": trace["unsupported_correct"],
            }
        batch[start.side] = {
            "pending": pending,
            "possibilities": len(groups[start.public]),
            "best": limits[start.public]["optimal_first"],
            "decisions": decisions,
        }
    if not batches or any("before" not in b or "after" not in b for b in batches.values()):
        raise ValueError("expected matched batches")
    return {
        "controllers": controllers,
        "cases": cases,
        "batches": list(batches.values()),
        "messages": list(messages),
        "words": words,
    }


def render(details, lang="zh"):
    mode = details["mode"]
    if mode not in STORAGE or lang not in LANGUAGES:
        raise ValueError("unknown storage mode or language")
    locale = LANGUAGES[lang]
    words = {key: pair[locale] for key, pair in COPY.items()}
    data = json.dumps(
        _payload(details, words), ensure_ascii=False, allow_nan=False, separators=(",", ":")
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
    details, _ = archive.read(run)
    page = render(details, lang)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(page)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("output", type=Path, metavar="OUTPUT.html")
    parser.add_argument("--run", type=Path, metavar="RUN.json", help="show one verified controller run")
    parser.add_argument("--lang", choices=LANGUAGES, default="zh", help="report language (default: zh)")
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
<label>{service}<select id="service"></select></label>
<label>{replay}<select id="replay"></select></label>
</div>
<p>{scenario}</p>
<div class="people">
<fieldset>
<legend id="owner-name">{owner}</legend>
<label>{target}<select id="owner"></select></label>
<label>{order}<select id="ownerOrder">
<option value="standing">{target}</option><option value="exception">{exception}</option>
</select></label>
</fieldset>
<fieldset>
<legend id="peer-name">{peer}</legend>
<label>{target}<select id="peer"></select></label>
<label>{order}<select id="peerOrder">
<option value="standing">{target}</option><option value="exception">{exception}</option>
</select></label>
</fieldset>
</div>
</div>
<section aria-labelledby="comparison">
<h2 id="comparison">{compare}</h2>
<blockquote lang="en" id="request"></blockquote>
<p>{guide}</p>
<div class="pair" id="panels" aria-live="polite"></div>
</section>
<section class="overview" aria-labelledby="summary">
<h2 id="summary">{overview}</h2>
<p id="model" hidden></p>
<table><thead><tr><th scope="col">{metric}</th><th scope="col">{before}</th><th scope="col">{after}</th></tr></thead>
<tbody id="rates"></tbody></table>
<p>{footer}</p>
<p>{cost}</p>
</section>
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
.people,fieldset{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
fieldset{margin:12px 0 0;padding:0;border:0;min-width:0}
legend{color:var(--sea);font-weight:600;padding:0 0 4px}
.picker p{font-size:.92rem;margin-top:14px}
h4{font-size:.93rem;margin:12px 0 0}
ol{padding-left:22px;margin:4px 0 10px;font-size:.92rem}
li+li{margin-top:5px}
article th:first-child{width:21%}
article table{margin:6px 0}
.path{font-weight:650;color:var(--ink);background:#edf3f2;padding:8px 10px;border-radius:6px}
@media(max-width:850px){.people{grid-template-columns:1fr;gap:0}}
@media(max-width:425px){fieldset{gap:6px}fieldset select{font-size:.9rem}}
"""
)

JS = """
"use strict";
const get = key => document.getElementById(key);
const {controllers,cases,batches,messages,words:w} = JSON.parse(get("data").textContent);
const fields = ["policy","service","owner","peer","ownerOrder","peerOrder","replay"];
const people = ["owner","peer"];

function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function row(parent, values, head=false) {
  const tr = parent.insertRow();
  values.forEach((value,i) => {
    const cell = node(head || !i ? "th" : "td");
    if (head || !i) cell.scope = head ? "col" : "row";
    cell.append(value);
    tr.append(cell);
  });
}
function panel(batch, side, members, policy) {
  const view = batch[side], run = view.decisions[policy];
  const box = node("article", undefined, side === "after" ? "current" : "");
  const status = node("div", undefined, "status");
  const safe = ["resolved","clean_pause"].includes(run.outcome);
  status.append(node("h3", w[side]), node("small", w[run.outcome], safe ? "ok" : "miss"));
  const pending = node("ol");
  pending.lang = "en";
  for (const i of view.pending) pending.append(node("li", messages[i]));
  function person(action) {
    if (action === "wait") return batch.replay;
    if (action.startsWith("ask_")) return Number(action.slice(-1));
    return null;
  }
  function actionLabel(action) {
    const i = person(action);
    if (i === null) return action === "pause" ? w.stop : w[action];
    return (action === "wait" ? w.wait : w.ask).replace("{name}", () => members[i].name);
  }
  box.append(status, node("h4", w.pending), pending,
    node("p", w.worlds + " · " + view.possibilities),
    node("p", w.best + " · " + view.best.map(actionLabel).join(w.or)),
    node("h4", w.actions), node("p", run.actions.map(actionLabel).join(" → "), "path"));
  const replies = run.actions.map(person).filter(i => i !== null);
  if (replies.length) {
    const details = node("details");
    details.append(node("summary", w.answers));
    for (const i of replies) {
      const m = members[i];
      details.append(node("p", m.name + " · " + m.updates[m.options.indexOf(batch.targets[i])]));
    }
    box.append(details);
  }
  box.append(node("p", (run.remaining === 1 ? w.certain : w.uncertain) + " · " + w.remaining + " " + run.remaining));
  const table = node("table"), released = run.actions.at(-1) === "release";
  row(table.createTHead(), [w.name,w.initial,w.installed,w.target], true);
  const body = table.createTBody();
  members.forEach((m,i) => {
    const match = run.installed[i] === batch.targets[i];
    const value = node("span", run.installed[i] + (released && !match ? " ×" : ""),
      released ? (match ? "ok" : "miss") : "");
    row(body, [m.name,m.saved,value,batch.targets[i]]);
  });
  box.append(table, node("p", released ?
    w.bad_writes + " " + run.bad + " · " + w.regressions + " " + run.damage : w.idle, run.bad ? "miss" : ""));
  if (released) box.append(node("p", w.unsupported + " " + run.unsupported +
    " · " + w.guessed_right + " " + run.guessed_right, run.unsupported ? "miss" : ""));
  if (run.contradicted) box.append(node("p", w.contradicted + " " + run.contradicted, "miss"));
  return box;
}

function select(key, value) {
  if (Array.from(get(key).options).some(o => o.value === value)) get(key).value = value;
}
function configure() {
  const {members} = cases[get("service").value];
  const replay = get("replay"), old = replay.value;
  replay.replaceChildren(new Option(w.none, "none"));
  people.forEach((key,i) => {
    const member = members[i];
    get(key+"-name").textContent = w[key] + " · " + member.name;
    get(key).replaceChildren(...member.options.map(v => new Option(v,v)));
    get(key).value = member.saved;
    replay.add(new Option(member.name, String(i)));
  });
  select("replay", old || "0");
}
function update() {
  const service = get("service").value, policy = get("policy").value;
  const replay = get("replay").value;
  const batch = batches.find(b => b.service === service && String(b.replay ?? "none") === replay &&
    people.every((key,i) => get(key).value === b.targets[i] &&
      (get(key+"Order").value === "exception") === b.order[i]));
  const {members,request} = cases[service];
  get("request").textContent = request;
  get("panels").replaceChildren(...["before","after"].map(s => panel(batch,s,members,policy)));
  const stats = controllers[policy];
  get("model").hidden = !stats.model;
  get("model").textContent = stats.model ? w.local + " · " + stats.model : "";
  get("rates").replaceChildren();
  for (const key of Object.keys(stats.before)) row(get("rates"), [w[key],stats.before[key],stats.after[key]]);
}
function followLink() {
  const state = new URLSearchParams(location.hash.slice(1));
  select("service",state.get("service"));
  configure();
  for (const key of fields) select(key,state.get(key));
  update();
}
for (const [name,c] of Object.entries(controllers)) get("policy").add(new Option(c.label,name));
get("policy").disabled = get("policy").options.length === 1;
select("policy","wait_first");
for (const key of Object.keys(cases)) get("service").add(new Option(w[key],key));
for (const key of fields) {
  get(key).addEventListener("change", () => {
    if (key === "service") configure();
    update();
    const hash = "#" + new URLSearchParams(fields.map(k => [k,get(k).value]));
    try { history.replaceState(null,"",hash); }
    catch { location.hash = hash; }
  });
}
window.addEventListener("hashchange",followLink);
followLink();
get("report").hidden = false;
"""

if __name__ == "__main__":
    main()
