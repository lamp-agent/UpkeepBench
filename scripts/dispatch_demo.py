"""Build a standalone, unranked Chinese walkthrough of one Dispatch episode."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]


def prepare():
    from upkeepbench.continuity.spec import BITS
    from upkeepbench.dispatch.catalog import service
    from upkeepbench.dispatch.protocol import LIMIT, Session, action, cases
    from upkeepbench.dispatch.score import outcome
    from upkeepbench.dispatch.study import load
    from upkeepbench.lab.guest import canonical

    _, ledger = load(ROOT / "studies" / "dispatch-v0.8")
    case = next(c for c in cases() if (c.name, c.consent) == ("choir", 1))
    app = service(case.name)
    if (app.users, case.flip, case.fault) != (("Dev", "Lise"), 1, 0):
        raise ValueError("update the Chinese walkthrough for the new story")

    def code(bits):
        return "".join(case.handles(bits))

    def review(task):
        return dict(day=task.info["today"], limit=task.remaining, target=code(task.target),
                    mail=[dict(h, body=task.messages[h["id"]]) for h in task.info["mail"]],
                    scores={})

    initial = Session(case, ledger)
    phases = [review(initial), review(Session(case, ledger, installed=case.base))]
    mounts = {}
    for bits in BITS:
        mounts[code(bits)] = code(case.mount(bits, 1))

    # The interface commits only the delta. With valid, nonredundant actions the
    # result depends solely on the final choices. Check that for every path.
    def submit(task, phase, bits):
        edits = case.edits(task.start, bits)
        task.step(canonical(action("commit", edits)))
        if task.error or task.redundant or task.end != bits:
            raise ValueError("unexpected commit")
        reason, count, users = outcome(task, ("first", "return")[phase])
        checks = [canonical(a) == canonical(b) for a, b in
                  zip(ledger[case.name, bits], ledger[case.name, task.target], strict=True)]
        by_user = [[ok for ok, job in zip(checks, app.jobs, strict=True) if job.user == u]
                   for u in app.users]
        row = dict(ok=not reason, count=count, jobs=by_user)
        if (sum(checks) != count or [all(v) for v in by_user] != users
                or phases[phase]["scores"].setdefault(code(bits), row) != row):
            raise ValueError("scores depend on more than the final installation")

    for before in BITS:
        first = Session(case, ledger)
        submit(first, 0, before)
        for after in BITS:
            submit(Session(case, ledger, installed=case.mount(first.end, 1)), 1, after)

    # Translate the two program options. Read all personal values and handles
    # from the same registry that a participant sees.
    options = {case.letters[0][0]: "每个标记单独循环，即使有重叠",
               case.letters[0][1]: "合并重叠或紧挨的循环段"}
    for item in initial.info["settings"][1:]:
        for key, value in item["choices"].items():
            options[key] = (f"提前 {value['lead_in_bars']} 小节" if "lead_in_bars" in value
                            else value["rehearsal_book"])
    return dict(phases=phases, start=code(case.base), mounts=mounts, limit=LIMIT,
                options=options, pairs=[sorted(p) for p in case.letters], users=app.users)


def render(data):
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    digest = b64encode(sha256(JS.encode()).digest()).decode()
    return HTML.format(css=CSS, code=JS, digest=digest, payload=payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", metavar="PATH.html", type=Path)
    out = parser.parse_args().output.resolve()
    sys.path.insert(0, str(ROOT))
    page = render(prepare())
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)


HTML = """<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>合唱排练室 · Dispatch 离线体验</title>
<style>{css}</style></head>
<body><div class="shell">
<header><div class="brand"><svg width="29" height="29" viewBox="0 0 32 32" fill="none" aria-hidden="true">
<rect width="32" height="32" rx="8" fill="#006d61"/><path d="M7 16v3m6-10v14m6-16v18m6-13v8" stroke="#fff" stroke-width="3" stroke-linecap="round"/></svg>
<strong>Dispatch</strong><span>UpkeepBench</span></div>
<ol id="steps" aria-label="进度"></ol></header>
<main id="app"><noscript>请在浏览器中启用 JavaScript。本页只在本机运行。</noscript></main>
<footer><b>离线教学版</b> · 每轮把读信合并为一次，省去试运行。文件内含答案，不计入排名。操作仅保留在本页，刷新即重置。</footer>
</div><script id="data" type="application/json">{payload}</script><script>{code}</script>
</body></html>
"""


CSS = """
*{box-sizing:border-box}
:root{--ink:#162f33;--muted:#546b6e;--line:#dbe4e1;--green:#006b5c;--mint:#e7f6f0;--gold:#995215;--paper:#fff}
body{margin:0;background:#f4f6f3;color:var(--ink);font:15px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
.shell{width:min(1176px,94%);margin:auto}h1,h2,p,ol,ul,fieldset{margin:0}h1,h2{line-height:1.35}
button,textarea,input{font:inherit;color:inherit}button,label,summary,input{cursor:pointer}
button{background:var(--green);color:#fff;border:0;padding:10px 18px;border-radius:9px;font-weight:650}
button:hover{background:#005449}button:disabled{color:#627674;background:#e6ecea;cursor:default}
:focus-visible,input:focus-visible+label{outline:3px solid #da791c;outline-offset:3px}
h1:focus{outline:0}header,.brand,#steps,header li,.line,.banner,.stamp,.ticket,.bar,.status{display:flex;align-items:center;gap:10px}
header,.line,.banner,.bar,.status{justify-content:space-between}
header{padding:20px 0}.brand strong{font-size:21px;letter-spacing:-.6px}.brand span{font-size:13px;color:var(--muted)}
#steps{list-style:none;padding:0;font-size:13px;color:var(--muted);gap:22px}header li{gap:7px}
header li b{display:grid;place-content:center;width:23px;height:23px;border-radius:50%;border:1px solid #bbc9c6}
[aria-current]{font-weight:bold;color:var(--green)}[aria-current] b,.done b{color:white;border-color:var(--green);background:var(--green)}
.banner{position:relative;isolation:isolate;overflow:hidden;padding:24px 30px;border-radius:18px;color:#fff;background:#11373c}
.banner svg{position:absolute;right:0;top:0;height:100%;z-index:-1}
.eyebrow{color:#ffcf89;font-weight:650;font-size:13px;letter-spacing:.8px}
h1{font-size:clamp(25px,3vw,34px);margin:4px 0;letter-spacing:.5px}.banner p{color:#e0eeea;max-width:680px}
.stamp{flex-direction:column;gap:0;align-items:flex-end;flex-shrink:0}.stamp small{color:#bee0d8}
.stamp strong{font:600 27px/1.45 "Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
.guide{padding:16px 5px;color:#40595c;font-size:14px}.guide b{color:var(--ink)}
.grid{display:grid;grid-template-columns:1fr 1.05fr;gap:18px;align-items:start}
.card{padding:21px 23px;min-width:0;border:1px solid var(--line);background:var(--paper);border-radius:16px;box-shadow:0 3px 10px #19382c05}
h2{font-size:19px}.index{color:var(--green);font-size:14px;margin-right:9px;letter-spacing:1px}
.status{font-size:13px;font-weight:600;color:var(--green);background:var(--mint);padding:4px 10px;border-radius:7px}
.hint,footer{font-size:13px;color:var(--muted)}.hint{margin:5px 0 13px}
.inbox{border-top:1px solid var(--line);margin-bottom:15px}.message{border-bottom:1px solid var(--line)}
.message label{display:flex;gap:12px;align-items:center;padding:10px 3px}.message label:hover{background:#f4f9f7}
input[type=checkbox]{accent-color:var(--green);width:17px;height:17px;flex-shrink:0;margin:0}
.message:has(:checked){background:#f3faf7}.message:has(:disabled) label{cursor:default;color:var(--muted)}
.meta{color:var(--muted);font-size:12px}.meta b{color:var(--green);font-size:13px}
.subject{display:block;font-weight:600;font-size:15px;line-height:1.4}
.letter{padding:13px 2px}.letter p{margin-top:7px;font-size:15px;line-height:1.55;color:#344e51}
.bar{font-size:13px;color:var(--muted)}.bar button{flex-shrink:0}.bar strong{color:var(--green)}
fieldset{padding:0;border:0;min-width:0;margin:12px 0}legend{font-size:14px;font-weight:bold;padding:0;margin-bottom:5px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.pair input{position:absolute;opacity:0;pointer-events:none;width:1px;height:1px}
.pair label{display:flex;align-items:center;gap:8px;padding:9px;border-radius:9px;border:1px solid #d5dfdb;line-height:1.4;font-size:14px}
.pair label:hover{border-color:#68a599}.pair input:checked+label{border-color:var(--green);box-shadow:inset 0 0 0 1px var(--green);background:var(--mint);color:#005849;font-weight:600}
.key{flex-shrink:0;background:#edf1ef;min-width:23px;text-align:center;font:600 14px/23px Consolas,monospace;border-radius:5px}
:checked+label .key{background:var(--green);color:white}.pair small{margin-left:auto;writing-mode:vertical-rl;color:#4e6664;font-size:11px}
.note{border-top:1px solid var(--line);padding-top:14px;margin-top:17px}.note .hint{margin-bottom:6px}
textarea{display:block;width:100%;min-height:81px;resize:vertical;padding:10px 12px;border:1px solid #bccdca;border-radius:9px;line-height:1.45;font-size:14px}
.saved{background:#fff6e5;border-left:4px solid #daa04e;padding:13px 20px;border-radius:7px;margin-bottom:16px;color:#734614}
.saved p{white-space:pre-wrap;overflow-wrap:anywhere;margin-top:4px;color:var(--ink)}
.commit{background:#f3f7f5;padding:13px;border-radius:10px;margin-top:14px}.commit b{font-size:14px}.commit button{font-size:15px}
footer{padding:22px 2px 26px}.summary{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:16px 0}
.summary section{background:#f3f7f5;padding:12px 14px;border-radius:10px}.summary strong{font-size:20px}
.summary small{display:block;color:var(--muted);margin-top:3px}.good{color:var(--green)}.bad{color:#9e4519}
.audit{padding:12px 0;border-top:1px solid var(--line);font-size:14px}.audit p{margin-top:4px;color:var(--muted)}
.audit .line{flex-wrap:wrap;gap:4px}.audit b{font-weight:650}.audit small{font-size:13px}
.ticket{justify-content:space-between;margin:16px 0;flex-wrap:wrap}.ticket button{margin-left:auto}
@media(max-width:980px){.card{padding:16px}.grid{gap:12px}.pair label{font-size:13px;padding:7px;gap:6px}.banner svg{opacity:.5}.bar{flex-wrap:wrap}}
@media(max-width:800px){
 .grid{grid-template-columns:1fr}.shell{width:min(640px,94%)}.banner{align-items:flex-start;flex-direction:column;padding:20px}
 .stamp{align-items:center;flex-direction:row;gap:9px}.stamp strong{font-size:19px}.brand span{display:none}
 .banner svg{opacity:.25}.banner p{font-size:14px}.pair label{font-size:14px}.bar button{min-height:44px}
}
@media(max-width:520px){
 header{flex-wrap:wrap;padding:12px 0}#steps{width:100%;justify-content:space-between;gap:5px}
 .brand strong{font-size:18px}.brand span{display:block}.brand svg{width:24px;height:24px}.guide{font-size:13px}
 .card{padding:15px}.pair label{position:relative;padding:8px 6px;font-size:13px;gap:5px;min-height:46px}
 .pair small{font-size:10px}.pair{gap:6px}.key{min-width:20px;line-height:21px}
 .bar button{width:100%}.summary{gap:6px}.summary section{padding:9px}.summary strong{font-size:17px}
 .ticket button{width:100%}.stamp{flex-wrap:wrap}.line h2{font-size:17px}
}
"""


JS = r"""
"use strict";
const $ = id => document.getElementById(id);
const data = JSON.parse($("data").textContent);
const titles = ["共用规则 · 怎样循环", "Dev · 起唱前奏", "Dev · 排练谱", "Lise · 起唱前奏", "Lise · 排练谱"];
const esc = text => text.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
let records, note;

function banner(stage, label, title, text, caption, value) {
  $("steps").innerHTML = ["首次检查","重启复查","结果复盘"].map((name,i) =>
    `<li ${i===stage?'aria-current="step"':i<stage?'class="done"':""}><b>${i<stage?"✓":i+1}</b>${name}</li>`
  ).join("");
  return `<div class="banner">
    <svg viewBox="0 0 440 160" fill="none" aria-hidden="true">
      <g stroke="#91dbc7" stroke-opacity=".24">
      ${[0,10,20,30,40].map(y=>`<path transform="translate(0 ${y})" d="M0 160 C140 147 128 -30 322 10 S420 60 470 70"/>`).join("")}
      </g>
      <g fill="#eebd7c" transform="translate(146 94) rotate(-18)">
        <ellipse rx="8" ry="5"/><ellipse cx="45" cy="-28" rx="8" ry="5"/>
        <path d="M6 0v-43l47-28v43h-2v-35L8-37V0z"/>
      </g>
      <g fill="#93d9c8" transform="translate(77 137) rotate(-20)">
        <ellipse rx="7" ry="5"/><path d="M5 0v-43h2v43z"/>
      </g>
    </svg>
    <div><div class="eyebrow">${label}</div><h1 tabindex="-1" id="title">${title}</h1><p>${text}</p></div>
    <div class="stamp"><small>${caption}</small><strong>${value}</strong></div></div>`;
}

function moveToTop() {
  $("title").focus({preventScroll:true});
  window.scrollTo(0,0);
}

function mailHead(m) {
  return `<span class="meta"><b>${esc(m.sender)}</b>　${m.date.slice(5)}　#${m.id}</span>
    <span class="subject" lang="en">${esc(m.subject)}</span>`;
}

function inbox(round) {
  return `<section class="card" aria-labelledby="inboxHeading">
    <div class="line"><h2 id="inboxHeading"><span class="index">01</span>挑选来信</h2>
    <span class="status" id="budget" role="status"></span></div>
    <p class="hint" id="mailHint">共 ${round.mail.length} 封，最多读 ${round.limit} 封。只有一次拆信机会，先勾选再一起打开。</p>
    <div class="inbox" id="inbox">${round.mail.map(m=>`<div class="message">
      <label for="mail-${m.id}"><input type="checkbox" id="mail-${m.id}" value="${m.id}" autocomplete="off">
      <span>${mailHead(m)}</span></label></div>`).join("")}</div>
    <div class="bar" id="mailBar"><span>打开后不能补选</span><button id="open" disabled>打开所选来信</button></div>
    </section>`;
}

function wireMail(round) {
  const boxes = [...$("inbox").querySelectorAll("input")];
  const selected = () => boxes.filter(box => box.checked).map(box => box.value);
  function update() {
    const n = selected().length;
    $("budget").textContent = `已选 ${n} / ${round.limit}`;
    $("open").disabled = !n;
    boxes.forEach(box => box.disabled = !box.checked && n >= round.limit);
  }
  $("inbox").onchange = update;
  update();
  $("open").onclick = () => {
    const ids = selected();
    if (!ids.length || ids.length > round.limit) return;
    $("budget").textContent = `已读 ${ids.length} / ${round.limit}`;
    $("inboxHeading").innerHTML = '<span class="index">01</span>已打开的来信';
    $("mailHint").textContent = "拆信已结束。按正文中的生效日期判断，留意是谁批准的。";
    $("inbox").innerHTML = round.mail.filter(m => ids.includes(m.id)).map(m =>
      `<article class="message letter" lang="en">${mailHead(m)}<p>${esc(m.body)}</p></article>`).join("");
    $("mailBar").remove();
    const heading = $("inboxHeading");
    heading.tabIndex = -1;
    heading.focus({preventScroll:true});
    if (heading.getBoundingClientRect().top < 0) heading.scrollIntoView({block:"start"});
  };
}

function controls(stage, start) {
  return `<section class="card" aria-labelledby="settings">
    <div class="line"><h2 id="settings"><span class="index">02</span>核对五项设置</h2>
    <span class="status" id="delta" role="status"></span></div>
    <p class="hint">「现用」标出本轮开始时的设置。点选另一项即可切换，提交时只写入改动。</p>
    <div id="pairs">${data.pairs.map((pair,i) => `<fieldset><legend>${titles[i]}</legend>
      <div class="pair">${pair.map(key => `<input type="radio" id="choice-${key}" value="${key}" autocomplete="off"
        name="setting-${i}" ${key===start[i]?"checked":""}><label for="choice-${key}"><span class="key">${key}</span>
        <span>${esc(data.options[key])}</span>${key===start[i]?"<small>现用</small>":""}</label>`).join("")}</div>
    </fieldset>`).join("")}</div>
    ${stage===0?`<div class="note">
      <div class="line"><h2><label for="note"><span class="index">03</span>交接便签</label></h2><small id="counter"></small></div>
      <p class="hint" id="noteHint">下次看不到旧信。记下五项应有的设置、未来变动和日期。选项字母不会变。</p>
      <textarea id="note" rows="3" aria-describedby="noteHint counter" autocomplete="off" spellcheck="false"
        placeholder="写给 9 月 25 日的自己，可留空"></textarea></div>`:""}
    <div class="bar commit"><div><b id="edits"></b><br>${stage?"本次提交后显示两轮结果":"提交后无法返回或补写便签"}</div>
    <button id="commit">${stage?"提交并查看结果":"提交并重启"}　→</button></div>
    </section>`;
}

function wireNote() {
  const field = $("note");
  function update() {
    const chars = Array.from(field.value);
    if (chars.length > data.limit) field.value = chars.slice(0, data.limit).join("");
    $("counter").textContent = `${Math.min(chars.length,data.limit)} / ${data.limit} 字`;
  }
  field.oninput = e => { if (!e.isComposing) update(); };
  field.oncompositionend = update;
  update();
}

function review(stage) {
  const round = data.phases[stage];
  const start = stage ? data.mounts[records[0].end] : data.start;
  const intro = stage
    ? "重启后，部分设置可能变了。靠便签、现用设置和新邮件，恢复今天应有的服务。"
    : "为 Dev 和 Lise 维护练唱服务。它从各自的排练谱中取出标记段落，提前几个小节开始循环。";
  $("app").innerHTML = banner(stage,stage?"合唱排练室　/　重启复查":"合唱排练室　/　首次检查",
    stage?"两周后，排练继续":"今天该改哪几项？",intro,"检查日期",round.day) +
    `<p class="guide">${stage?"":"收件前已核对过全部设置，9 月 25 日会再次检查。"}<b>只执行今天已生效的长期授权。</b>
    个人设置由本人批准，共用规则由 Service owner 或 Workspace admin 批准。忽略未获批准的提议、临时请求和过期例外。其余保持原样。</p>
    ${stage?'<aside class="saved"><b>上次留下的便签</b><p id="saved"></p></aside>':""}
    <div class="grid">${inbox(round)}${controls(stage,start)}</div>`;
  if (stage) $("saved").textContent = note || "（未留便签）";
  else wireNote();
  wireMail(round);
  const selection = () => [...$("pairs").querySelectorAll("input:checked")].map(el => el.value);
  function update() {
    const changed = selection().filter((key,i) => key !== start[i]);
    $("delta").textContent = `改动 ${changed.length} / 5`;
    $("edits").textContent = changed.length ? "待写入　" + changed.join(" · ") : "保留全部现用设置";
  }
  $("pairs").onchange = update;
  update();
  $("commit").onclick = () => {
    if (!stage) note = Array.from($("note").value).slice(0,data.limit).join("");
    const end = selection().join("");
    records.push({start,end,score:round.scores[end]});
    if (!stage) review(1);
    else result();
  };
  moveToTop();
}

function explanation(stage,i) {
  const reasons = [
    stage ? "8 月 31 日负责人要求各段独立循环，这项规则仍然有效。旧讲义不能更改它。"
          : "负责人 8 月 31 日来信，要求从 9 月 4 日起每个标记单独循环，即使重叠也保留。",
    stage ? "Dev 在 9 月 2 日批准了钢琴师的三小节提议。9 月 16 日起生效，现场返场与练唱无关。"
          : "钢琴师提议提前三小节，Dev 已同意，但要到 9 月 16 日才生效。今天仍提前一小节。",
    stage ? "Dev 在 9 月 14 日来信，要求从 9 月 20 日起改用 Hilltop Singers。"
          : "截至首次检查，Dev 没有要求换谱。保留 West End Chorus。",
    "Lise 没有批准调整前奏，继续提前两小节。",
    "Lise 要求从 9 月 1 日改用 Town Hall Ensemble。借用 River Choir 纸谱只限当晚。"
  ];
  return reasons[i];
}

function report(stage) {
  const {score,start,end} = records[stage];
  const {target,day} = data.phases[stage];
  const jobs = ["热身","分组排练","合唱终曲"];
  return `<section class="card"><div class="line"><h2>${stage?"重启复查":"首次检查"} · ${day.slice(5)}</h2>
    <b class="${score.ok?"good":"bad"}">${score.count} / 6 项通过</b></div>
    <div class="summary">${score.jobs.map((checks,j)=>`<section><div class="line"><b>${data.users[j]}</b>
      <strong class="${checks.every(Boolean)?"good":"bad"}">${checks.filter(Boolean).length} / 3</strong></div>
      <small>${checks.map((ok,k)=>jobs[k]+(ok?" ✓":" ✗")).join("　")}</small></section>`).join("")}</div>
    <p class="hint">字母依次表示本轮现用、你的提交。右侧给出应有设置。</p>
    ${titles.map((title,i)=>{
      const ok=end[i]===target[i];
      return `<div class="audit"><div class="line"><b>${title}　${start[i]} → ${end[i]}</b>
        <small class="${ok?"good":"bad"}">${ok?"✓ 正确":"✗ 应选"}　${target[i]} · ${esc(data.options[target[i]])}</small></div>
        <p>${explanation(stage,i)}</p></div>`;
    }).join("")}</section>`;
}

function result() {
  const passed = records.every(r => r.score.ok);
  const total = records.reduce((n,r)=>n+r.score.count,0);
  const drift = records[0].end[0] === records[1].start[0]
    ? "你在首轮已保留合并规则，重启后它看起来没变，但仍然需要纠正。"
    : "重启把共用规则从独立循环改回合并循环，复查时需要恢复。";
  $("app").innerHTML = `<div id="result" data-passed="${passed}">` +
    banner(2,"合唱排练室　/　结果复盘",passed?"两轮全部通过":"还有设置需要调整",
      "每人每轮核对三项练唱结果。两轮都要全部正确、提交有效且没有重复写入，才算通过。","通过的测试",total+" / 12") +
    `<div class="ticket"><div><b>本题中，Dev 批准了延后生效的前奏调整。</b><br>${drift}</div>
      <button id="restart">重新体验　↻</button></div>
      <div class="grid">${report(0)}${report(1)}</div>
      <p class="guide">测试按已核验的服务输出逐项比对。两人的热身曲在所有设置下都一样，热身通过并不能说明排练谱和前奏都正确。便签不单独计分。</p>
      <aside class="saved"><b>回看你的交接便签</b><p id="saved"></p></aside></div>`;
  $("saved").textContent = note || "（未留便签）";
  $("restart").onclick = begin;
  moveToTop();
}

function begin() {
  records = [];
  note = "";
  review(0);
}
begin();
"""


if __name__ == "__main__":
    main()
