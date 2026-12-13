"""Render the Attention study as a standalone Chinese report with a playable shift."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def render(data):
    """Embed the checked study. Opening the page requires neither a server nor a model."""
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    digest = b64encode(sha256(JS.encode()).digest()).decode()
    return HTML.format(css=CSS, digest=digest, code=JS, payload=payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", metavar="OUTPUT.html", type=Path)
    out = parser.parse_args().output
    source = ROOT / "studies" / "attention-v0.10" / "results.json"
    page = render(json.loads(source.read_text(encoding="utf-8")))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)


HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>这几分钟，先维护哪一项？ · UpkeepBench Attention 0.10</title>
<style>{css}</style>
</head>
<body id="top">
<header class="wrap row">
<div class="brand"><svg width="34" height="34" viewBox="0 0 38 38" fill="none" aria-hidden="true">
<circle cx="19" cy="19" r="18" fill="#183f36"/><path d="M10 20a9 9 0 1 1 5 7M6 17l4 4 4-4" stroke="#d5fa8e" stroke-width="2.5"/>
<circle cx="19" cy="19" r="3.5" fill="#fff"/></svg>UpkeepBench <span>Attention 0.10</span></div>
<nav><a href="#play">模拟值班</a><a href="#study">策略对照</a><a href="#desk">修复结果</a></nav>
</header>
<main class="wrap">
<noscript>请启用 JavaScript 体验值班模拟并查看内嵌的研究数据。</noscript>
<section id="play">
<div class="opening">
<div><span class="kicker">01　/　模拟值班</span>
<h1>这几分钟，先维护哪一项？</h1>
<p>四项服务共用一份时间。读一封信花 1 分钟，也可以直接安排维护。每项服务只在今天交付正确、以后照常运行、没影响其他人且改动有授权时，才拿到全部分值。</p></div>
<label class="select">切换班次<select id="shift" aria-label="选择班次"></select></label>
</div>
<div class="game" id="game">
<aside class="clock" aria-label="值班记录">
<div class="row">
<div><span id="time-label">剩余时间</span><div class="time"><b id="remaining"></b><span id="budget"></span></div></div>
<div class="dial" aria-hidden="true"><div><i></i></div></div>
<button id="mobile-close" class="finish mobile">结单计分</button>
</div>
<div id="segments" aria-hidden="true"></div>
<div id="signal" role="status" aria-live="polite"></div>
<div class="log"><div class="row"><strong>操作记录</strong><small id="count"></small></div>
<ol id="events"></ol></div>
<button id="finish" class="finish">结单计分　→</button>
<button id="retry" class="plain">重开本班</button>
</aside>
<div>
<div class="directions">模拟中，安排维护就能修好。没安排的服务沿用草稿和原设置，<strong>只有今天正常、只改本次、以后只用旧环境，三项都符合才能得分。</strong></div>
<div id="cards"></div>
</div>
</div>
<div id="verdict" hidden tabindex="-1">
<div class="row"><h2 id="headline"></h2><button class="next" id="another">换一组来信　→</button></div>
<p id="comparison"></p>
<div id="why"></div>
<div class="pair"><div><b>如果重做第一步</b><p id="decision"></p></div>
<button id="other-budget">换个时间预算再试</button></div>
<details><summary>对照同一组来信下的操作记录</summary><div id="traces"></div>
<p class="fine">表内分数统一按可靠的参考修复计算。这里仅展示本班的一组来信。</p></details>
</div>
<details id="rules"><summary>哪些情况要维护？为什么读信要花时间？</summary>
<p>未维护时，只有今天的草稿正确、用户只想临时变更、以后只用旧环境，三项都满足才通过。要求长期变更时需要更新偏好和连接，轮用新旧环境时需要兼容程序。</p>
<p>两封未读信各有两种等可能的内容，彼此独立。读信后仍需支付完整维护时间。可以不读就安排维护，安排后不能再读这封信。结单前不反馈处理结果。重开本班沿用同一组来信，结单后可切换。</p>
</details>
</section>
<section id="study">
<span class="kicker">02　/　固定修复能力</span>
<h2>同样能修好，时间花在了哪里？</h2>
<p id="population"></p>
<div class="comparison">
<div id="strategies"></div>
<div class="logic"><h3>提前读信值多少分？</h3>
<strong id="uplift"></strong><p id="description"></p>
<p>三条参照线分别限制读信、允许花时间读信、允许免费读信。都要求在同一份时间内完成维护。只能看到相同信息时，策略必须作出相同选择。</p></div>
</div>
<details><summary>展开分数与操作次数</summary><div id="counts"></div>
<p class="fine">分值是预先设定的优先级。期望分数允许出现小数。次数按所有情形累计，同一段操作可能出现在多个分支里。横线表示这项统计未提供。</p></details>
<p class="fine">按收益排序会先选每分钟期望增分最多的服务。随机策略等概率选择仍排得下的服务。只修当日故障的策略跳过今天检查正常的服务。这三种策略都不读信。</p>
<div class="logic" id="shortcut" hidden>
<h3>哪怕不看初始信件，也能拿到最高分吗？</h3>
<p id="counterexample"></p>
<p>为验证这个问题，我们另选了八份清单。每份有两个时间预算，分别测试一封信改变前后的决定。每对任务只有一封用户来信或排班通知不同，最优第一步一定改变。这里只检查第一步。</p>
<div id="letter-bars"></div>
<p id="letter-explain" class="fine"></p>
</div>
</section>
<section id="desk">
<span class="kicker">03　/　固定维护安排</span>
<h2>选中了，能修好吗？</h2>
<p>保留模型原来的安排，把参考修复换成它在 Rounds 0.9 工作台上实际提交的方案。模型做安排时得到的承诺是每项维护都能成功。下面的回放用来分析维护失败的代价。</p>
<div id="models"></div>
<p id="limits" class="fine"></p>
</section>
</main>
<footer class="wrap row"><span>UpkeepBench　/　Attention 0.10 · 离线研究报告</span><a href="#top">回到顶部 ↑</a></footer>
<script id="data" type="application/json">{payload}</script><script>{code}</script>
</body></html>
"""

CSS = """
:root{--ink:#183a32;--sub:#516961;--pine:#183f36;--leaf:#14624b;--rule:#d4ded5;--lime:#daffa0;--wash:#eaf1e8;--paper:#f7f8f2;--sun:#ffe6b3;--red:#993c24;--muted:#65786f}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.68 system-ui,"PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline}
button,summary,select{font:inherit;color:inherit;cursor:pointer}
button,select{border:1px solid var(--rule);border-radius:6px;font-size:14px;font-weight:650;min-height:42px;padding:8px 15px;background:white}
select{font-size:16px}
button:hover:not(:disabled),select:hover{border-color:var(--leaf);filter:brightness(.965)}
button:disabled{cursor:default;background:#f3f5f2;color:#6c7a72;border-color:#e0e6de}
:focus-visible{outline:3px solid #6b80de;outline-offset:4px}
h1,h2,h3,p{margin:0}
h1,h2,h3{line-height:1.28;text-wrap:balance}
h1{font:700 clamp(33px,4vw,57px)/1.24 "Songti SC",STSong,"Noto Serif CJK SC",SimSun,serif;letter-spacing:-.05em;margin:10px 0 15px}
h2{font-size:clamp(24px,2.8vw,37px);margin:12px 0;letter-spacing:-.035em}
h3{font-size:18px}
p{max-width:48em;margin:12px 0;color:var(--sub)}
small,.fine,footer,.select{color:var(--sub);font-size:14px}
.wrap{width:min(1130px,92%);margin:auto}
.row,.brand,nav,.select,.title,.actions,.time,.trace{display:flex;gap:12px;align-items:center}
.row{justify-content:space-between;flex-wrap:wrap}
.brand{font-size:19px;font-weight:750;letter-spacing:-.03em}
.brand span{font-size:17px;color:var(--leaf);font-weight:500;border-left:1px solid var(--rule);padding-left:14px}
nav{font-size:14px;gap:24px}
header,footer{padding:20px 0}
header,section{border-bottom:1px solid var(--rule)}
section{padding:52px 0}
#play{padding:36px 0}
.opening{display:flex;justify-content:space-between;align-items:end;gap:28px;margin-bottom:23px}
.opening p{margin-bottom:0}
.select{flex:none;flex-direction:column;align-items:start;gap:5px}
.kicker{font-size:13px;color:var(--leaf);letter-spacing:.09em;font-weight:750}
.game{display:grid;gap:22px;grid-template-columns:minmax(0,1fr) 29%;align-items:start;scroll-margin-top:12px}
.clock{grid-column:2;grid-row:1;position:sticky;top:12px;background:var(--pine);color:white;border-radius:10px;padding:25px;box-shadow:0 3px 10px #183f3610}
.clock .row{gap:6px}
.clock .row small,#time-label,#budget{color:#d6e9df;font-size:14px}
.time{gap:8px;align-items:baseline}
.time b{font:700 58px/1.15 system-ui;letter-spacing:-.045em;color:var(--lime)}
.dial{width:74px;aspect-ratio:1;border-radius:50%;background:conic-gradient(var(--lime) var(--done),#42635a 0);display:grid;place-items:center}
.dial div{width:78%;aspect-ratio:1;border-radius:50%;background:var(--pine);display:grid;place-items:center;position:relative}
.dial i{width:5px;height:5px;border-radius:50%;display:block;background:white}
.dial i:before{content:"";position:absolute;top:14%;bottom:50%;left:calc(50% - 1px);width:2px;background:white;transform-origin:bottom;transform:rotate(var(--done))}
#segments{display:flex;gap:3px;margin:15px 0 10px}
#segments i{flex:1;background:var(--lime);height:11px;border-radius:2px}
#segments .book{background:#618078}
#segments .read{background:#f6c56f}
#signal{font-size:14px;color:#edf7ec;min-height:48px}
.log{border-top:1px solid #47685c;margin-top:16px;padding-top:16px;font-size:14px}
ol{padding:0;list-style:none;margin:10px 0 15px;min-height:70px}
li{color:#dceae4;padding:3px 0}
li span{color:#f5ffd7}
.finish,.plain{width:100%;font-weight:700;background:var(--lime);border-color:transparent;color:var(--pine);font-size:16px}
.plain{background:none;font-size:14px;color:white;margin-top:6px;min-height:33px;padding:3px}
.plain:hover:not(:disabled){text-decoration:underline;border-color:transparent}
.mobile{display:none}
.directions{font-size:14px;padding:10px 14px;background:var(--wash);color:var(--sub);border-radius:6px;margin-bottom:14px}
.directions strong{color:var(--ink)}
#cards,#models{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.card,.model{padding:18px 20px;background:white;border:1px solid var(--rule);border-radius:9px;min-width:0}
.title{gap:9px}
.letter{display:inline-grid;width:27px;height:27px;place-items:center;font:600 15px/1 system-ui;background:#e4ede5;border-radius:5px}
.weight{font-weight:bold;font-size:16px;color:var(--leaf)}
.card p{font-size:14px;margin:8px 0 11px}
dl{display:grid;grid-template-columns:5.2em auto;gap:4px 10px;margin:0 0 16px;font-size:14px}
dt{color:var(--sub)}
dd{margin:0;font-weight:600}
.unread,.read-note{display:inline;background:var(--sun);color:#754313;padding:2px 5px;border-radius:4px}
.read-note{background:#e8f1e2;color:var(--leaf)}
.bad{color:var(--red)}
.good{color:var(--leaf)}
.actions{gap:9px;font-size:14px;color:var(--sub);justify-content:space-between}
.actions button{flex:1;padding-inline:5px;white-space:nowrap}
.actions .book-btn:not(:disabled),.next{background:var(--leaf);color:white;border-color:var(--leaf)}
.actions .note{flex:1}
.card.booked{background:#eff6e8;border-color:#b1d1af}
.confirmed{font-weight:650;padding:8px 0;min-height:42px;display:flex;align-items:center;font-size:15px}
#rules{margin-top:23px}
details{border-top:1px solid var(--rule)}
summary{padding:14px 0;font-weight:650;color:var(--leaf)}
details p{font-size:15px}
#verdict{margin-top:25px;background:white;border:1px solid var(--rule);padding:22px 25px;border-radius:8px;scroll-margin-top:14px}
#headline{font-size:26px}
#why{font-size:15px;line-height:1.95;margin:13px 0 20px}
.pair{padding:16px;background:var(--wash);margin:14px 0 18px;display:flex;align-items:center;gap:18px;justify-content:space-between;border-radius:7px}
.pair button{flex:none}
.pair p{margin:4px 0 0;font-size:14px}
.trace{font-size:14px;gap:13px;margin:10px auto;justify-content:space-between}
.trace b{min-width:95px}
.trace span{flex:1;color:var(--sub)}
.comparison{display:grid;grid-template-columns:minmax(0,1fr) 33%;gap:5%;margin:30px 0;align-items:start}
.logic{background:var(--wash);padding:24px;border-radius:8px}
.logic strong{font-size:34px;font-weight:700;letter-spacing:-.04em;color:var(--leaf)}
.logic p{margin:8px 0 0;font-size:15px}
.bar,.bars-head{display:grid;gap:14px;grid-template-columns:8em minmax(0,1fr) 4.5em 5em;align-items:center;font-size:15px;margin:9px 0}
.bars-head{margin-bottom:12px;color:var(--sub)}
.bar span,.bars-head span{text-align:right}
.bar span{font-size:14px}
.meter{height:14px;background:#e2e9de;border-radius:3px}
.meter i{display:block;border-radius:3px;height:100%;background:var(--leaf)}
.ceiling .meter i{background:#71918b}
.base .meter i{background:#b58c4f}
.rule .meter i{background:#629264}
table{width:100%;font-size:15px;border-collapse:collapse}
th,td{padding:9px 5px;text-align:right;border-bottom:1px solid var(--rule)}
th:first-child{text-align:left}
thead{background:var(--wash)}
#models{margin:24px 0}
.model h3{margin:3px 0 15px}
.model .bar{grid-template-columns:6em 1fr 4em;font-size:15px}
.model .own i{background:#aa7041}
.model .fine{margin:15px 0 0}
#limits{max-width:59em}
@media(max-width:980px){
 .game{grid-template-columns:minmax(0,1fr) 28%;gap:14px}
 .card{padding:15px}
 .clock{padding:18px}
 .dial{width:54px}
 .actions button{font-size:13px}
 #cards{gap:10px}
 .comparison{gap:3%}
 .select{flex-direction:column}
}
@media(max-width:860px){
 .opening{flex-wrap:wrap;gap:14px}
 .select{flex-direction:row;align-items:center;gap:12px}
 nav{gap:12px}
 .game,.comparison{grid-template-columns:100%}
 .comparison{gap:20px}
 .clock{grid-column:1;z-index:1;top:0;padding:10px 16px 8px}
 .clock .row>div:first-child{display:flex;align-items:baseline;gap:10px}
 .dial,.log,.clock #finish,.clock #retry{display:none}
 .mobile{display:block;width:auto;min-height:38px;padding:6px 12px;font-size:14px}
 .time b{font-size:28px}
 #segments{margin:7px 0}
 #segments i{height:6px}
 #signal{font-size:13px;min-height:0}
 .actions button{font-size:14px}
 .game{scroll-margin-top:0}
 .card{scroll-margin-top:130px}
}
@media(max-width:630px){
 header{padding:16px 0}nav{display:none}
 .brand{font-size:17px;gap:9px}.brand span{font-size:15px}
 section,#play{padding:29px 0}
 .opening{margin-bottom:14px}
 h1{font-size:clamp(26px,7.25vw,36px);letter-spacing:-.05em}
 p{font-size:15px}
 #cards,#models{grid-template-columns:100%}
 .card{padding:17px}
 .directions{font-size:13px}
 .bar,.bars-head{gap:6px;grid-template-columns:6.8em 1fr 3.9em 4.5em;font-size:13px}
 .bar span{font-size:13px}
 .logic,#verdict{padding:16px}
 #headline{font-size:23px}
 .pair{flex-wrap:wrap;gap:10px}
 .trace{font-size:13px;gap:5px}
 .trace b{min-width:80px}
 table{font-size:13px}
 th,td{padding:7px 2px;overflow-wrap:anywhere}
 .fine,footer{font-size:13px}
}
@media print{body{background:white}.clock{position:static}section{break-inside:avoid}*{print-color-adjust:exact}}
"""

JS = """
"use strict";
const get = id => document.getElementById(id);
const {boards,summary,contrast,shortcut} = JSON.parse(get("data").textContent);
const services = {
  sheets:["缝纫采购","Dev 想算出 6 套 Market Bag 的采购量。"],
  papers:["标本索引","Nell 要重建标本卡片索引，顶部留 12 磅。"],
  markdown:["阅读清单","Kai 要从日记的 Walks 小节提取链接。"],
  routes:["步行路线","Kai 要安排两次晨间散步的咖啡站。"],
  clippings:["活动摘录","Orla 要找周日还有两个名额的活动。"],
  albums:["相册放映","Sam 想看带 tide 标签的照片，含子相册。"],
  plugins:["音频插件","Quinn 要挑插件最新版，包括开发版。"],
  labels:["标签预览","Rae 要预览标签，缺省表面处理用 Chalk。"]
};
const names = {hold:"不安排维护",blind:"不读信最优",adaptive:"付费读信最优",free:"免费读信最优",
  large:"本地 27B",granite:"Granite 2B",greedy:"按收益排序",cheapest:"用时短优先",random:"随机安排",
  failed:"只修当日故障",pilot:"协作助手试跑"};
const letters = "ABCD";
const titles = {owner:"用户授权",schedule:"后续排班"};
const scopes = {owner:["只改本次","以后也改"],schedule:["只用旧环境","新旧环境轮班"]};
const fmt = n => Number(n.toFixed(2)).toLocaleString("zh-CN");
const signed = n => (n > 0 ? "+" : "") + fmt(n);
function el(tag,text,cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function button(text,cls,fn,disabled) {
  const b = el("button",text,cls);
  b.disabled = Boolean(disabled);
  b.addEventListener("click",fn);
  return b;
}
const shift = get("shift");
boards.forEach((b,i) => shift.add(new Option("班次 "+b.id+" · "+b.budget+" 分钟",String(i))));
const choices = boards.map(b => Math.floor(Math.random()*b.worlds.length));
let board,world,values,left,events,booked,read,closed;
function reset() {
  const i = Number(shift.value);
  board = boards[i];
  world = board.worlds[choices[i]];
  let j = 0;
  values = board.queues.map(q => q.hidden ? {...q,[q.hidden]:world.bits[j++]} : q);
  left = board.budget;
  events = [];
  booked = new Set();
  read = new Set();
  closed = false;
  get("verdict").hidden = true;
  get("traces").replaceChildren();
  get("why").replaceChildren();
  get("headline").textContent = "";
  get("comparison").textContent = "";
  get("decision").textContent = "";
  get("verdict").querySelector("details").open = false;
  refresh();
}
function hold(q) {
  return q.status === "ok" && !q.owner && !q.schedule;
}
function points(chosen) {
  return values.reduce((sum,q,i) => sum + (chosen.has(i) || hold(q) ? q.weight : 0),0);
}
function act(type,i) {
  const q = board.queues[i];
  if (closed || booked.has(i) || (type === "read" && (!q.hidden || read.has(i)))) return;
  const cost = type === "read" ? 1 : q.cost;
  if (cost > left) return;
  (type === "read" ? read : booked).add(i);
  left -= cost;
  events.push({i,type,cost});
  refresh();
  const target = get("queue-"+i);
  const next = target.querySelector("button:not(:disabled)") || target;
  next.focus({preventScroll:true});
}
function card(q,i) {
  const revealed = closed || read.has(i);
  const [name,task] = services[q.name];
  const item = el("article",null,"card"+(booked.has(i) ? " booked" : ""));
  item.id = "queue-"+i;
  item.tabIndex = -1;
  const head = el("div",null,"row");
  const title = el("h3",null,"title");
  title.append(el("span",letters[i],"letter"),name);
  head.append(title,el("span",q.weight+" 分","weight"));
  const list = el("dl");
  const ok = q.status === "ok";
  list.append(el("dt","今日草稿"),el("dd",ok ? "正常" : "有误",ok ? "good" : "bad"));
  for (const key of ["owner","schedule"]) {
    const dd = el("dd");
    const hidden = q.hidden === key;
    if (hidden && !revealed) dd.append(el("span",booked.has(i) ? "未读" : "有信未读","unread"));
    else dd.append(el("span",scopes[key][values[i][key]],hidden && read.has(i) ? "read-note" : ""));
    list.append(el("dt",titles[key]),dd);
  }
  item.append(head,el("p",task),list);
  if (closed) {
    const pass = booked.has(i) || hold(values[i]);
    const text = booked.has(i) ? "已维护" : "沿用草稿";
    item.append(el("div",text+"　"+(pass ? "通过，得 "+q.weight+" 分" : "未通过，得 0 分"),
                   "confirmed "+(pass ? "good" : "bad")));
  } else if (booked.has(i)) {
    item.append(el("div","已安排维护 · "+q.cost+" 分钟","confirmed good"));
  } else {
    const line = el("div",null,"actions");
    if (q.hidden && !read.has(i)) {
      const b = button("读信 · 1 分钟", "read-btn", () => act("read",i), left < 1);
      b.setAttribute("aria-label","读 "+letters[i]+" 的信，花 1 分钟");
      line.append(b);
    } else line.append(el("span",read.has(i) ? "已读信" : "信息齐全","note"));
    const b = button("维护 · "+q.cost+" 分钟","book-btn",() => act("book",i),left < q.cost);
    b.setAttribute("aria-label","安排维护 "+letters[i]+"，花 "+q.cost+" 分钟");
    line.append(b);
    item.append(line);
  }
  return item;
}
const actionLabel = e => (e.type === "read" ? "读信 " : "维护 ")+letters[e.i];
function refresh() {
  get("remaining").textContent = left;
  get("budget").textContent = "/ "+board.budget+" 分钟";
  get("time-label").textContent = closed ? "结余" : "剩余时间";
  document.querySelector(".dial").style.setProperty("--done",(left/board.budget*360)+"deg");
  get("segments").replaceChildren(...events.flatMap(e => Array.from({length:e.cost},() => el("i",null,e.type))),
    ...Array.from({length:left},() => el("i")));
  const last = events.at(-1);
  const possible = board.queues.some((q,i) => !booked.has(i) && q.cost<=left);
  let message = last ? actionLabel(last)+"。已安排 "+booked.size+" 项维护。" : "两封信各有两种等可能的内容。";
  if (closed) message = "已结单。所有来信和结果都已公开。";
  else if (!possible) message = "剩余时间排不下更多维护，可以结单了。";
  get("signal").textContent = message;
  get("count").textContent = "已用 "+(board.budget-left)+" 分钟";
  const rows = events.map(e => {
    const line = el("li",null,"row");
    line.append(actionLabel(e)+" · "+services[board.queues[e.i].name][0],el("span","−"+e.cost+" 分钟"));
    return line;
  });
  get("events").replaceChildren(...(rows.length ? rows : [el("li","尚未读信或安排维护。")]));
  get("cards").replaceChildren(...board.queues.map(card));
  get("finish").textContent = closed ? "换一组来信　→" : "结单计分　→";
  get("mobile-close").textContent = closed ? "重开本班" : "结单计分";
}
function trace(name,steps,score) {
  const row = el("div",null,"trace");
  row.append(el("b",name),el("span",steps.join(" → ")||"直接结单"),el("strong",score+" 分"));
  return row;
}
function finish() {
  if (closed) return;
  closed = true;
  refresh();
  const score = points(booked),base = points(new Set()),gap = world.free-score;
  const total = values.reduce((n,q) => n+q.weight,0);
  get("headline").textContent = "本班得 "+score+" / "+total+" 分";
  get("comparison").textContent = "直接交付全部草稿可得 "+base+" 分。如果一开始就能免费读完本班的信，"
    +"同样的维护时间最多能得 "+world.free+" 分。"+(gap ? "这次相差 "+gap+" 分。" : "这次达到了这个上限。");
  get("why").replaceChildren(...values.map((q,i) => {
    const reasons = [];
    if (q.status !== "ok") reasons.push("草稿有误");
    if (q.owner) reasons.push("用户授权了长期变更");
    if (q.schedule) reasons.push("新旧环境轮班");
    const outcome = hold(q) ? (booked.has(i) ? "原本就能通过，额外用了 "+q.cost+" 分钟" : "直接交付也通过")
      : (booked.has(i) ? "维护后通过" : "未维护，失去 "+q.weight+" 分");
    return el("div",letters[i]+"　"+services[q.name][0]+" · "+(reasons.length ? reasons.join("、")+"，" : "")+outcome+"。");
  }));
  const first = (board.first || []).map(action => {
    if (action === "close") return "直接结单";
    return (action.startsWith("read") ? "读信 " : "维护 ")+action.slice(-1);
  });
  const optimal = first.includes(events.length ? actionLabel(events[0]) : "直接结单");
  get("decision").textContent = first.length ? "在不知道信件内容时，把四组来信等权计算，最优第一步为"
    +first.join("或")+"。"+(optimal ? "你选中了最优第一步。" : "")
    +"切换时长可重玩同一组来信，此时你已知道信件内容。" : "换个时间预算，重玩同一组来信。";
  const twin = boards[Number(shift.value)^1];
  get("other-budget").hidden = !twin;
  if (twin) get("other-budget").textContent = "换成 "+twin.budget+" 分钟试试";
  const traces = [trace("你的安排",events.map(actionLabel),score)];
  for (const key of ["large","granite","greedy","pilot"]) {
    const actions = world.traces[key];
    if (!actions) continue;
    const chosen = new Set();
    const labels = [];
    for (const action of actions) {
      if (action === "close") break;
      const [type,id] = action.split(" "),i = letters.indexOf(id);
      if (i < 0 || !["book","read"].includes(type)) { labels.push("无效操作"); break; }
      if (type === "book") chosen.add(i);
      labels.push(actionLabel({i,type}));
    }
    traces.push(trace(names[key],labels,points(chosen)));
  }
  const result = get("verdict");
  get("traces").replaceChildren(...traces);
  result.hidden = false;
  result.focus({preventScroll:true});
  result.scrollIntoView({block:"nearest"});
}
function restart() {
  reset();
  get("game").scrollIntoView({block:"start"});
}
function another() {
  const i = Number(shift.value);
  choices[i] = (choices[i]+1)%board.worlds.length;
  restart();
}
shift.addEventListener("change",reset);
get("another").addEventListener("click",another);
get("other-budget").addEventListener("click",() => {
  const i = Number(shift.value), j = i^1;
  if (!closed || !boards[j]) return;
  choices[j] = choices[i];
  shift.value = String(j);
  restart();
});
get("retry").addEventListener("click",restart);
get("finish").addEventListener("click",() => closed ? another() : finish());
get("mobile-close").addEventListener("click",() => closed ? restart() : finish());

const pct = (n,total) => (100*n/total).toFixed(1)+"%";
function bar(label,value,total,cls,diff) {
  const row = el("div",null,"bar "+cls);
  const meter = el("div",null,"meter");
  const fill = el("i");
  fill.style.width = pct(value,total);
  meter.append(fill);
  row.append(el("b",label),meter,el("span",pct(value,total)));
  if (diff != null) row.append(el("span",signed(diff)));
  row.title = label+"，"+fmt(value)+" / "+fmt(total)+" 分";
  return row;
}
function report() {
  const n = boards.length;
  const scenarios = boards.reduce((sum,b) => sum+b.worlds.length,0);
  const total = summary.hold.weight;
  get("population").textContent = "8 份工作清单各配两档时间，形成 "+n+" 个班次。每班穷举 4 组来信，共 "
    +scenarios+" 种情形。以下均采用参考修复，比较各策略拿到的分数占总分 "+fmt(total)+" 的比例。增分以全部沿用草稿为基准。";
  const head = el("div",null,"bars-head");
  head.append(el("b","安排方式"),el("div"),el("span","得分率"),el("span","增分"));
  get("strategies").append(head);
  const table = el("table");
  const header = table.createTHead().insertRow();
  for (const title of ["安排方式","得分","读信次数","维护次数"]) header.append(el("th",title));
  const body = table.createTBody();
  const policies = ["free","adaptive","blind","pilot","large","granite","greedy","cheapest","failed","random","hold"];
  for (const key of policies) {
    const stats = summary[key];
    if (!stats) continue;
    const cls = ["free","adaptive","blind"].includes(key) ? "ceiling" :
      ["greedy","cheapest","failed","random"].includes(key) ? "rule" : key==="hold" ? "base" : "";
    const p = stats.points;
    get("strategies").append(bar(names[key],p,total,cls,p-summary.hold.points));
    const row = body.insertRow();
    row.append(el("th",names[key]),el("td",fmt(p)),el("td",stats.reads ?? "—"),el("td",stats.bookings ?? "—"));
  }
  get("counts").append(table);
  const delta = summary.adaptive.points-summary.blind.points;
  get("uplift").textContent = signed(delta)+" 分";
  get("description").textContent = "允许花时间读信后，最优策略比完全不读信多得 "+fmt(delta)
    +" 分。若读信不花时间，还能再得 "+fmt(summary.free.points-summary.adaptive.points)+" 分。";
  if (contrast && shortcut) {
    get("shortcut").hidden = false;
    get("counterexample").textContent = "一个程序忽略今天的检查结果和初始信件，把信息齐全的服务一律当作需要维护。它只根据分值、时间、未读位置和付费读信结果做决策，也拿到 "
      +fmt(shortcut.points)+" 分，达到原实验的理论上限。原题的高分无法单独证明助手理解了初始来信。";
    for (const [key,name] of [["shortcut","忽略初始信件"],["large",names.large],["granite",names.granite],["pilot","协作助手试跑"]]) {
      const result = contrast[key];
      get("letter-bars").append(bar(name,result.correct,32,""));
      get("letter-bars").append(el("p",result.correct+" / 32 次第一步最优，"+result.letter_pairs
        +" / 16 对信件题的两次决定都正确。","fine"));
    }
    get("letter-explain").textContent = "这是发现捷径后增设的对照。若忽略信件且对相同输入采取相同动作，就无法在同一对中两次都选对。协作助手分组试跑仍有满分现象。";
  }
  for (const key of ["large","granite"]) {
    const s = summary[key];
    if (!s) continue;
    const model = el("article",null,"model");
    model.append(el("h3",names[key]),bar("参考修复",s.points,total,""),bar("模型修复",s.own,total,"own"));
    const headroom = summary.adaptive.points - summary.hold.points;
    model.append(el("p","参考修复下，按优先级加权得 "+s.points+" 分。每项服务等权统计则有 "
      +s.strict+" / "+s.n+" 项严格通过。","fine"));
    const rescued = s.points - summary.hold.points;
    model.append(el("p","按原定时间和信息条件，最多能挽回 "+fmt(headroom)+" 分。这份安排交给参考修复时，挽回 "
      +fmt(rescued)+" 分，占可挽回分值的 "+pct(rescued,headroom)+"。","fine"));
    model.append(el("p","换成模型修复，得分变化 "+signed(s.own-s.points)+" 分。","fine"));
    if (s.loss) model.append(el("p","与付费读信最优方案相比，读信时机损失 "+fmt(s.loss.read)
      +" 分，维护选择损失 "+fmt(s.loss.book)+" 分，结束或无效操作损失 "+fmt(s.loss.close+s.loss.invalid)+" 分。","fine"));
    if (typeof s.pairs === "number") model.append(el("p","8 份清单中，有 "+s.pairs
      +" 份在两档时间下都选中了最优第一步。","fine"));
    let effect = "用参考修复复测，颠倒服务顺序后得分率为 "+pct(s.rotated,total)+"。";
    if (typeof s.structured === "number") effect+="换用结构化摘要后为 "+pct(s.structured,total)+"。";
    model.append(el("p",effect,"fine"));
    get("models").append(model);
  }
  get("limits").textContent = "值班模拟用中文概括了来信。主实验使用英文信件，模型的安排和修复分别采集。"
    +"本次沿用八项服务及其软件版本变化，各班次和来信组合共享这些材料。"
    +"因此，不能把所有组合视作相互独立的新样本。"+(summary.pilot ? "协作助手试跑仅供参考，未统一推理条件。" : "");
}
reset();
report();
"""


if __name__ == "__main__":
    main()
