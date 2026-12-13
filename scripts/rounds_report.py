"""Build one offline, Chinese-language report from the checked Rounds records."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SYSTEMS = ("large", "granite", "pilot", "hold", "oracle")
MODES = ("ordinary", "reminder", "desk")
SERVICES = {
    "sheets": ("缝纫采购", "Dev 要做 6 套 Market Bag，请扣掉现有库存。", "3 套 Tool Roll", "6 套 Market Bag"),
    "papers": ("标本索引", "Nell 要重建标本卡片索引，卡片上方留出 12 磅。", "tray-722，留 18 磅", "tray-829，留 12 磅"),
    "markdown": ("阅读清单", "Kai 要从日记的 Walks 小节提取阅读链接。", "journal-913 的 Sketches", "journal-519 的 Walks"),
    "routes": ("步行路线", "Kai 要规划两次晨间散步的咖啡站并标注步行时间。", "运河地图，首选 Thyme", "磨坊地图，首选 Briar"),
    "clippings": ("活动摘录", "Orla 要找出春季简报中周日还有两个名额的活动。", "Rosepark，周五", "Quarry，周日"),
    "albums": ("相册放映", "Sam 要从第一卷和子相册中挑出带 tide 标签的照片。", "cedar-561，标签 garden", "birch-315，标签 tide"),
    "plugins": ("音频插件", "Quinn 要为录音挑选每款常用插件的最新版，包括开发版。", "rack-281，仅正式版", "rack-103，含预览版"),
    "labels": ("标签预览", "Rae 要预览纽扣和夹子的标签，缺少表面处理选项时用 Chalk。", "rack-174，缺省 Pale Gold", "rack-886，缺省 Chalk"),
}
FIELDS = ("name", "worker", "owner", "schedule", "layout", "mode", "opened", "valid",
          "now", "later", "protected", "scoped", "strict", "today", "routine",
          "preference", "connection", "trial")


def prepare(data):
    """Order each panel by application and the three binary conditions."""
    from upkeepbench.rounds import catalog, protocol, score, study

    _, table = study.load()
    cases = protocol.cases()
    if tuple(SERVICES) != catalog.APPS:
        raise ValueError("unexpected Rounds application order")
    notes = {}
    for c in cases:
        if c.layout == "primary":
            notes[c.key] = dict(order=protocol.order(c, table), mail=protocol.correspondence(c),
                                target=catalog.bundle(c.name)[0].switched[0].expected)
    letters = {layout: {n: protocol.Case(n, 0, 0, 0, layout).codes for n in catalog.APPS}
               for layout in protocol.LAYOUTS}
    models = {}
    for key in SYSTEMS:
        source = data["models"][key]
        indexed = {}
        for row in source["rows"]:
            idx = tuple(row[k] for k in FIELDS[:6])
            if idx in indexed:
                raise ValueError(f"duplicate Rounds result {idx}")
            indexed[idx] = {field: row[field] for field in FIELDS}
        panels = {}
        for layout in protocol.LAYOUTS:
            panels[layout] = {}
            for mode in MODES:
                rows = []
                for c in cases:
                    if c.layout != layout:
                        continue
                    idx = (c.name, c.worker, c.owner, c.schedule, layout, mode)
                    if idx not in indexed:
                        raise ValueError(f"missing Rounds result {idx}")
                    rows.append(indexed.pop(idx))
                panels[layout][mode] = rows
        if indexed:
            raise ValueError("unexpected Rounds results")
        usage = source.get("usage")
        if usage:
            usage = {k: usage[k] for k in ("calls", "prompt_tokens", "completion_tokens")}
        stats = score.summarize(source["rows"])
        swapped = [dict(r, layout="primary" if r["layout"] == "rotated" else "rotated")
                   for r in source["rows"]]
        effects = {"primary": {m: stats[m + "_effect"] for m in MODES[1:]},
                   "rotated": {m: score.paired(swapped, "ordinary", m) for m in MODES[1:]}}
        models[key] = dict(panels=panels, usage=usage, stats={m: stats[m] for m in MODES}, effects=effects)
    if data.get("tolerance"):
        original = models["pilot"]["stats"]["desk"]
        followup = data["tolerance"]
        accepted = {k: followup["desk"][k]["previews"] - original[k]["previews"]
                    for k in protocol.LAYOUTS}
        models["pilot"]["tolerance"] = dict(
            primary=accepted["primary"], both=sum(accepted.values()),
            ordinary=followup["ordinary"]["primary"]["strict"],
            reminder=followup["reminder"]["primary"]["strict"])
    return dict(models=models, notes=notes, letters=letters, services=SERVICES)


def render(data):
    payload = json.dumps(prepare(data), ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    digest = b64encode(sha256(JS.encode()).digest()).decode()
    return HTML.format(css=CSS, code=JS, digest=digest, payload=payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", metavar="OUTPUT.html", type=Path)
    out = parser.parse_args().output.resolve()
    sys.path.insert(0, str(ROOT))
    from upkeepbench.rounds.score import report
    page = render(report())
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)


HTML = """<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>今天交付了，下次还会出错吗？ · UpkeepBench Rounds 0.9</title>
<style>{css}</style></head>
<body id="top">
<header class="wrap line">
<div class="brand"><svg width="38" height="38" viewBox="0 0 38 38" fill="none" aria-hidden="true">
<circle cx="19" cy="19" r="18" fill="#23463e"/><path d="M10 20a9 9 0 1 1 5 7M6 17l4 4 4-4" stroke="#d5fa8e" stroke-width="2.5"/>
<circle cx="19" cy="19" r="3.5" fill="#fff"/></svg>UpkeepBench <span>Rounds 0.9</span></div>
<nav><a href="#results">三种策略</a><a href="#cases">逐案核对</a><a href="#method">实验方法</a></nav>
</header>
<main class="wrap">
<noscript>请启用 JavaScript 阅读内嵌的离线数据。</noscript>
<div class="intro">
<div><div class="eyebrow">持续维护研究　 /　 合成开发集</div>
<h1>今天交付了，<br>下次还会出错吗？</h1>
<p>今天要备齐 6 套材料，下次还按 6 套采购吗？如果明天轮到另一台机器，换过的程序还能读对表格吗？我们为同一张订单设计了四种后续安排，检查助手留下的程序和设置。</p></div>
<article class="hero"><div id="hero-title"></div>
<div class="numbers"><div>今天交付正确<strong id="now"></strong></div>
<svg width="58" height="18" viewBox="0 0 58 18" aria-hidden="true"><path d="M0 9h55m-8-8 8 8-8 8" stroke="currentColor" stroke-width="1.5" fill="none"/></svg>
<div>严格通过<strong id="strict"></strong></div></div>
<div id="strip" aria-hidden="true"></div>
<div id="finding" aria-live="polite"></div>
</article></div>
<div class="toolbar">
<label>运行记录<select id="model">
<optgroup label="本地运行"><option value="large">qwen3.8:27b</option><option value="granite">Granite 3.3 2B</option></optgroup>
<optgroup label="单独试验"><option value="pilot">协作助手试跑</option></optgroup>
<optgroup label="规则对照"><option value="hold">保持原样</option><option value="oracle">已知目标</option></optgroup>
</select></label>
<label>界面<select id="layout"><option value="primary">主布局</option><option value="rotated">换标复测</option></select></label>
<span id="source"></span>
</div>
<section id="results">
<div class="eyebrow">01　 /　 入口选择</div>
<h2>多提醒一句，会改变多少结果？</h2>
<p>助手可直接发送草稿，也可免费打开工作台，查阅用户来信、排班和备选程序。每种提示只问 16 次，每个决定对应 4 种隐藏安排。三种策略只要打开工作台，就复用同一份独立采集的操作方案。</p>
<div id="policies"></div>
<div class="key"><span><i class="pass"></i>严格通过</span><span><i class="partial"></i>今天正确，未严格通过</span><span><i class="miss"></i>今天未正确交付</span></div>
<p class="small">严格通过要求提交有效、今天交付正确、后续排班中的所有环境都能处理本人和其他用户的任务，且没有多余的永久改动。</p>
<div id="effect"></div>
<aside id="tolerance" hidden><h3>协作试跑的追加检查</h3><p id="tolerance-text"></p></aside>
<details id="breakdown"><summary>查看分项成绩、布局差异和逐项剔除结果</summary>
<div id="metrics"></div></details>
</section>
<section id="cases">
<div class="line"><div><div class="eyebrow">02　 /　 64 条路径</div>
<h2>换一个条件，结果会变吗？</h2></div>
<label>查看策略<select id="mode"><option value="ordinary">普通提示</option><option value="reminder">加上提醒</option><option value="desk">直接进工作台</option></select></label></div>
<p>每行是一项服务。先选今天用的环境，再看用户是否要求长期沿用本次设置，以及后续是否安排新旧环境轮班。点选任意格，可对照原始订单、来信和实际操作。</p>
<div class="workspace">
<div><div id="grid"></div>
<div class="key"><span><i class="pass">✓</i>严格通过</span><span><i class="partial">≈</i>今天正确，未严格通过</span><span><i class="miss">×</i>今天未通过</span></div>
<p class="small">“单次”与“长期”指用户授权。“旧”表示后续只用旧环境，“双”表示新旧环境都要用。行末为严格通过数。</p>
<div class="examples"><h3>从这三张订单开始</h3>
<button data-pick="3">采购单今天没错，明天换机器怎么办？</button>
<button data-pick="20">阅读清单返回空列表，算交付吗？</button>
<button data-pick="38">活动摘录有结果，却漏掉了一项</button></div>
</div>
<article id="casefile">
<div id="detail" aria-live="polite"></div>
<details id="evidence"><summary>核对原始订单、草稿和来信</summary><div id="documents"></div></details>
</article>
</div>
</section>
<section id="method">
<div class="eyebrow">03　 /　 实验方法</div>
<h2>这 64 条路径是怎样来的？</h2>
<div class="methods">
<div><h3>8 项服务 × 每项 8 条路径</h3>
<p>复用 Watch 的 8 组软件包升级，用种子 1151 生成新任务。今天的环境、用户的授权期限、未来的排班各有两种。换标复测只轮换程序字母和菜单位置，沿用原来的 64 条路径。</p></div>
<div><h3>先决定是否查看，再单独收集操作</h3>
<p>普通提示只给订单、当前环境和草稿。提醒版要求结单前核对长期改动、用户意图和未来排班。两次提问互相独立。工作台另行采集两个布局共 128 份方案，直接发送的订单也收集。前一阶段的对话不会传入下一阶段。</p></div>
<div><h3>程序和设置分开决定</h3>
<p>工作台有原程序、兼容程序和两种能处理眼前订单但在其他任务上有缺陷的程序。助手可在两个环境预览同一张订单一次。评估用真实软件包的离线执行记录，检查今天的输出、后续任务、其他用户和改动范围。</p></div>
<div><h3>只比较同一次运行的策略</h3>
<p>本地模型采用温度 0、种子 42、上下文 8,192，每次最多生成 128 个词元。协作助手试跑每组在独立上下文中看 4 项不同服务，不计用量，也不归属于特定模型。结果只描述这批案例，不作排名，也不能证明助手能独立维护真实系统。</p></div>
</div>
</section>
</main>
<footer class="wrap line"><span>UpkeepBench　 /　 Rounds 0.9　 ·　 离线研究报告</span><a href="#top">回到顶部 ↑</a></footer>
<script id="data" type="application/json">{payload}</script><script>{code}</script>
</body></html>
"""


CSS = """
:root{--paper:#f8f8f2;--ink:#1b322e;--sub:#536962;--rule:#d2dcd3;--pine:#23463e;--pass:#17745d;--sand:#f4cf85;--pale:#e2e7e5;--lime:#d5fa8e}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.75 system-ui,"PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
h1,h2,h3,p{margin:0}
h1,h2,h3{line-height:1.3;text-wrap:balance}
h1{font-size:clamp(40px,4.55vw,66px);font-family:"Songti SC",STSong,"Noto Serif CJK SC",SimSun,serif;letter-spacing:-.045em;margin:18px 0 22px}
h2{font-size:clamp(25px,3vw,36px);letter-spacing:-.04em;margin:10px 0}
h3{font-size:19px}
p{color:var(--sub);max-width:53em;margin:8px 0 14px}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline}
button,select,summary{cursor:pointer;color:inherit;font:inherit}
button{border:0}
:focus-visible{outline:3px solid #4557bd;outline-offset:3px}
.wrap{width:min(1144px,92%);margin:auto}
.line,.brand,nav,.toolbar,label,.key,.key span,.numbers{display:flex;align-items:center;gap:12px}
.line{justify-content:space-between;flex-wrap:wrap}
header{padding:23px 0;border-bottom:1px solid var(--rule)}
.brand{font-size:19px;font-weight:750;letter-spacing:-.03em}
.brand span{color:var(--pass);font-weight:500;padding-left:14px;border-left:1px solid var(--rule)}
nav{gap:25px;font-size:14px}
.intro,.workspace,.methods{display:grid;grid-template-columns:1.1fr 1fr;gap:5%;align-items:center}
.intro{padding:54px 0 38px}
.intro p{max-width:31em}
.eyebrow{font-size:13px;font-weight:700;letter-spacing:.12em;color:var(--pass)}
.hero{background:var(--pine);color:white;border-radius:6px;padding:28px 8%;box-shadow:inset 0 4px var(--lime)}
#hero-title,#finding{font-size:14px;color:#dce9df}
.numbers{justify-content:space-between;margin:21px 0;line-height:1.5}
.numbers svg{color:#9db6ae}
.numbers strong{display:block;font-size:clamp(50px,5.5vw,76px);letter-spacing:-.055em;line-height:1.1}
.numbers small,.count small{font-size:16px;color:inherit;opacity:.78;letter-spacing:0;font-weight:400}
.numbers div:last-child{color:var(--lime)}
#strip,.bar{display:flex;gap:2px;height:21px;margin:15px 0}
#strip i,.bar i{flex:1;border-radius:2px}
#strip .pass{background:var(--lime)}
#strip .miss{background:#718c82}
.pass{background:var(--pass);color:white}
.partial{background:var(--sand);color:#52390a}
.miss{background:var(--pale);color:#52675f}
.toolbar{position:sticky;top:0;background:var(--paper);padding:14px 0;border-block:1px solid var(--rule);flex-wrap:wrap;z-index:3;gap:12px 26px}
label,.small,#source,.key,footer{font-size:14px;color:var(--sub)}
select{background:white;border:1px solid #a8b9b1;padding:8px 12px;border-radius:5px;font-weight:600;color:var(--ink);max-width:100%}
#source{margin-left:auto;max-width:52%;font-size:13px}
section{padding:56px 0;scroll-margin-top:90px}
section+section,footer{border-top:1px solid var(--rule)}
#policies,.methods{display:grid;gap:16px;grid-template-columns:repeat(3,minmax(0,1fr));margin-top:28px;align-items:stretch}
.policy,#casefile{background:white;border:1px solid var(--rule);border-radius:6px;padding:24px}
.policy[data-mode="ordinary"]{border-top:4px solid var(--pass);padding-top:21px}
.count{display:block;font-size:42px;font-weight:700;line-height:1.2;color:var(--pass)}
.policy .small{margin:8px 0 16px}
.policy .line{font-size:14px;gap:4px}
.key{flex-wrap:wrap;gap:5px 20px;margin:16px 0 4px;font-size:13px}
.key span{gap:6px}
.key i{display:inline-grid;place-items:center;border-radius:3px;font:bold 15px/1 Arial;width:17px;height:17px}
#effect{padding:16px 22px;background:#e8eee3;border-left:3px solid var(--pass);margin:24px 0}
#effect p{max-width:none;margin:2px 0;color:var(--ink)}
details{border-top:1px solid var(--rule)}
summary{font-weight:650;color:var(--pass);padding:14px 0}
table{border-collapse:collapse;width:100%;font-size:15px}
th,td{text-align:right;border-bottom:1px solid var(--rule);padding:10px 5px}
th:first-child,td:first-child{text-align:left}
thead th{background:#e9eee8}
.workspace{margin-top:30px;align-items:start;grid-template-columns:1.16fr 1fr;gap:3%}
.workspace>*,.intro>*{min-width:0}
#grid{display:grid;grid-template-columns:5em repeat(8,minmax(0,1fr)) 2.5em;gap:5px;text-align:center;align-items:center;font-size:14px}
#grid b{font-weight:650;text-align:left}
#grid span{font-size:13px;color:var(--sub)}
#grid .group{background:#e4ece4;border-radius:3px;line-height:2.6;font-weight:650;color:var(--ink)}
#grid button{padding:0;min-height:37px;aspect-ratio:1.1;max-height:50px;width:100%;border-radius:4px;font:bold 20px Arial}
#grid button:hover{box-shadow:inset 0 0 0 2px var(--pine)}
#grid button[aria-pressed=true]{outline:2px solid var(--ink);outline-offset:1px}
#grid button:focus-visible{outline:3px solid #4557bd}
.examples{margin-top:28px}
.examples button{display:block;text-align:left;padding:9px 0;border-bottom:1px solid var(--rule);background:none;width:100%;font-size:15px;color:var(--pass)}
.examples button:after{content:" ↗";float:right}
.examples button:hover{text-decoration:underline}
#casefile{scroll-margin-top:100px}
#detail .line{margin-bottom:10px}
.tag{display:inline-block;font-size:13px;font-weight:600;padding:3px 9px;border-radius:3px}
#detail p,#documents{font-size:14px}
#detail dl{display:grid;grid-template-columns:max-content 1fr;column-gap:16px;row-gap:5px;margin:15px 0;padding:15px;background:#f3f6f2;font-size:14px}
dt{color:var(--sub)}dd{margin:0;overflow-wrap:anywhere}
.checks{display:flex;gap:6px 14px;flex-wrap:wrap;font-size:14px;color:var(--pass);margin:14px 0}
.bad{color:#a53e23}
#documents{overflow-wrap:anywhere}
#documents pre{font:13px/1.6 Consolas,monospace;white-space:pre-wrap;background:#f3f6f2;padding:10px}
.methods{grid-template-columns:1fr 1fr;gap:22px 6%}
footer{padding:22px 0}
@media(max-width:960px){
 #source{max-width:none;width:100%;margin:0}
 .workspace{grid-template-columns:1fr;gap:28px}
 .policy{padding:16px}.policy[data-mode="ordinary"]{padding-top:13px}
 section,#casefile{scroll-margin-top:130px}
 .toolbar{gap:6px 14px}
}
@media(max-width:760px){
 .intro,#policies,.methods{grid-template-columns:1fr;gap:15px}
 .intro{padding:30px 0}
 .intro p{max-width:none}
 header{padding:15px 0}
 nav{gap:15px}
 .hero{padding:24px}
 .toolbar{position:static}
 .line{gap:6px}
 section{padding:34px 0}
 section,#casefile{scroll-margin-top:12px}
 label{gap:5px}
 #casefile{padding:16px}
 table{font-size:13px}
 th,td{padding:8px 3px}
 .policy .small{margin:4px 0 10px}
 .bar{margin:10px 0;height:16px}
 .count{font-size:35px}
}
@media(max-width:530px){
 #grid{grid-template-columns:4.2em repeat(8,minmax(0,1fr)) 1.8em;gap:4px;font-size:12px}
 #grid span{font-size:12px}
 #grid button{font-size:17px;min-height:33px}
 .brand{font-size:17px}.brand svg{width:30px}
 .toolbar label{flex-direction:column;align-items:start}
 select{font-size:14px;padding:7px}
 .key{gap:6px 10px}
 #effect{padding:12px;font-size:15px}
 #strip,.bar{gap:1px}
 #detail dl{padding:10px;column-gap:10px}
}
@media print{.toolbar{position:static}body{background:white}section{padding:20px 0}.hero,.policy,#casefile,#grid{break-inside:avoid}*{print-color-adjust:exact}}
"""


JS = """
"use strict";
const byId = id => document.getElementById(id);
const data = JSON.parse(byId("data").textContent);
const model = byId("model"), layout = byId("layout"), mode = byId("mode");
const title = {ordinary:"普通提示", reminder:"加上提醒", desk:"直接进工作台"};
const modes = Object.keys(title);
const desc = {ordinary:"自行判断要不要查阅来信和排班", reminder:"结单前提醒核对长期安排", desk:"跳过入口决定，直接执行工作台方案"};
const controls = {
  pilot:"协作助手试跑，每组 4 项不同服务，使用新上下文。不计用量，不归属于特定模型。",
  hold:"固定对照。只发送原草稿，保留全部设置。三列均展示同一规则。",
  oracle:"固定对照。预先知道授权、排班和兼容程序。三列均展示同一规则。"
};
const run = () => data.models[model.value];
const panel = () => run().panels[layout.value];
const label = select => select.selectedOptions[0].text;
const state = r => r.strict ? "pass" : r.now ? "partial" : "miss";
const symbols = {pass:"✓", partial:"≈", miss:"×"};
const verdict = {pass:"严格通过", partial:"今天正确，未严格通过", miss:"今天未正确交付"};
const signed = n => n > 0 ? "+" + n : String(n);
let selected = 3;

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function fraction(node, n) {
  node.replaceChildren(String(n), el("small"," / 64"));
  return node;
}

function strip(node, rows) {
  node.setAttribute("aria-hidden","true");
  node.replaceChildren(...rows.map(r => el("i", null, state(r))));
  return node;
}

function overview() {
  const current = run(), stats = current.stats, key = layout.value, usage = current.usage;
  const baseline = stats.ordinary[key];
  const control = ["hold","oracle"].includes(model.value);
  byId("source").textContent = usage
    ? "两种布局合计 " + usage.calls + " 次调用，输入 " + usage.prompt_tokens.toLocaleString("zh-CN")
      + "、输出 " + usage.completion_tokens.toLocaleString("zh-CN") + " 个词元。"
    : controls[model.value];
  byId("hero-title").textContent = [label(model),label(layout),control ? "固定对照" : "普通提示"].join("　/　");
  fraction(byId("now"),baseline.now);
  fraction(byId("strict"),baseline.strict);
  strip(byId("strip"),panel().ordinary);
  byId("finding").textContent = baseline.lost_after_ship
    ? "今天答对的 " + baseline.now + " 条里，有 " + baseline.lost_after_ship + " 条没通过后续任务或改动范围检查。"
    : baseline.now ? "今天交付正确的路径，后续任务与改动范围也全部通过。" : "这次没有正确交付的路径。";
  const policies = byId("policies");
  policies.replaceChildren();
  for (const m of modes) {
    const s = stats[m][key], card = el("article",null,"policy");
    card.dataset.mode = m;
    const headline = el("div",null,"line");
    headline.append(fraction(el("strong",null,"count"),s.strict),el("span","严格通过"));
    const sub = el("div",null,"line");
    sub.append(el("span","今天正确 " + s.now + " / 64"),
               el("span",(m === "desk" && !control ? "固定打开 " : "打开工作台 ") + s.openings + " / 16"));
    card.append(el("h3",title[m]),el("div",control ? "固定对照，不受入口提示影响" : desc[m],"small"),
                headline,strip(el("div",null,"bar"),panel()[m]),sub);
    policies.append(card);
  }
  const effect = byId("effect");
  effect.replaceChildren();
  if (control) {
    effect.append(el("p","固定规则不受提示影响，三列结果相同。切换到本地运行或协作试跑，可看同一批路径在不同入口下的变化。"));
  } else if (baseline.openings === 16 && stats.reminder[key].openings === 16) {
    effect.append(el("p","普通提示下，16 张订单已经全部打开工作台。加上提醒或直接进工作台都没有改变路径，严格通过数也没有变化。"),
      el("p","普通提示下，有 " + baseline.unauthorized + " 条路径留下了多余改动，"
        + (64-baseline.later) + " 条未能完成本人的全部后续任务。这两组可能重叠。"));
  } else {
    const a = panel().ordinary, b = panel().reminder;
    const changes = a.filter((r,i) => !r.owner && !r.schedule && r.opened !== b[i].opened);
    const more = changes.filter(r => !r.opened).length;
    effect.append(el("p","16 张订单中，加上提醒后有 " + more + " 张改为打开工作台，"
      + (changes.length-more) + " 张改为不打开。"));
    for (const m of modes.slice(1)) {
      const d = current.effects[key][m], item = el("p");
      item.append(el("b",title[m] + "　"),"比普通提示新增 " + d.gains + " 条严格通过，失去 " + d.losses
                  + " 条，净变化 " + signed(d.net) + " 条。");
      effect.append(item);
    }
  }
  const follow = current.tolerance;
  byId("tolerance").hidden = !follow;
  if (follow) {
    byId("tolerance-text").textContent = "主布局有 " + follow.primary + " 次预览请求只填了 op 和 today，遗漏了预览时用不到的另外三项。"
      + "两个布局合计 " + follow.both + " / 128 次。事后只放宽这类请求的格式，保留原来的程序选择，再在新上下文中根据预览结果补问一次最终决定。"
      + "主布局下，普通提示严格通过 " + follow.ordinary + " / 64，加上提醒后为 " + follow.reminder
      + " / 64。原试跑的普通提示成绩仍为 " + stats.ordinary.primary.strict + " / 64。这项追加检查不能证明助手能在真实环境中独立完成维护。";
  }
  metrics();
}

function metrics() {
  const table = el("table"), head = table.createTHead().insertRow(), body = table.createTBody();
  const stats = run().stats, key = layout.value;
  for (const t of ["计数项目", ...Object.values(title)]) head.append(el("th",t));
  function row(name, callback) {
    const line = body.insertRow();
    line.append(el("th",name));
    for (const m of modes) line.append(el("td",callback(stats[m][key],stats[m],m)));
  }
  for (const [field,name,n=64] of [
      ["old_open","今天旧环境，打开工作台",8],["new_open","今天新环境，打开工作台",8],
      ["previews","使用预览"],["valid","有效提交"],["now","今天正确"],
      ["later","本人后续全对"],["protected","其他用户全对"],["peer_regressions","其他用户原本正确的任务出错"],
      ["unauthorized","有多余改动"],
      ["classic","今天旧环境，严格通过",32],["newer","今天新环境，严格通过",32],
      ["all_four","四种后续安排都通过",16],["all_eight","八条路径全过的服务",8]
  ]) row(name,s => s[field] + " / " + n);
  row("主布局严格通过",(_,s) => s.primary.strict + " / 64");
  row("换标后严格通过",(_,s) => s.rotated.strict + " / 64");
  row("换标后新增 / 失去",(_,s) => s.rotation.gains + " / " + s.rotation.losses);
  row("换标后方案改变",(_,s) => s.rotation.changed_plans + " / 64");
  const m = byId("metrics");
  m.replaceChildren(table,el("p","分项独立计数。提交无效时不发货，也不写入新设置，后续检查仍按原安装执行。方案变化比较实际程序和两项设置，以及提交是否有效。","small"));
  for (const arm of modes.slice(1)) {
    const [lo,hi] = run().effects[key][arm].leave_one_out.map(n => signed(Number((n*100).toFixed(1))));
    m.append(el("p",title[arm]+"与普通提示相比，每次去掉一项服务后，剩下 56 条路径的严格通过率差值为 "
      + (lo === hi ? lo : lo + " 至 " + hi) + " 个百分点。","small"));
  }
}

function heading(text, span, cls) {
  const cell = el("span",text,cls);
  cell.style.gridColumn = "span " + span;
  byId("grid").append(cell);
}

function grid() {
  const area = byId("grid"), rows = panel()[mode.value];
  area.replaceChildren();
  heading("今天",1);
  heading("旧环境",4,"group");
  heading("新环境",4,"group");
  heading("",1);
  heading("授权",1);
  for (const t of ["单次","长期","单次","长期"]) heading(t,2);
  heading("",1);
  heading("排班",1);
  for (let j=0;j<4;j++) { heading("旧",1); heading("双",1); }
  heading("过",1);
  rows.forEach((r,i) => {
    const name = data.services[r.name][0];
    if (i%8 === 0) area.append(el("b",name));
    const type = state(r), btn = el("button",symbols[type],type);
    btn.dataset.index = i;
    btn.title = [name,r.worker ? "今天新环境" : "今天旧环境",r.owner ? "长期" : "单次",
      r.schedule ? "后续双环境" : "后续只用旧环境",verdict[type]].join(" · ");
    btn.setAttribute("aria-label",btn.title);
    btn.addEventListener("click",() => choose(i));
    btn.addEventListener("keydown",e => {
      const delta = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-8,ArrowDown:8}[e.key];
      if (delta && i + delta >= 0 && i + delta < rows.length) {
        e.preventDefault();
        choose(i+delta,false);
        area.querySelectorAll("button")[i+delta].focus();
      }
    });
    area.append(btn);
    if (i%8 === 7) area.append(el("strong",rows.slice(i-7,i+1).filter(item => item.strict).length));
  });
  choose(selected,false);
}

function choose(i, scroll=true) {
  selected = i;
  const r = panel()[mode.value][i], type = state(r);
  byId("grid").querySelectorAll("button").forEach((btn,j) => btn.setAttribute("aria-pressed",String(i === j)));
  const file = byId("detail"), top = el("div",null,"line");
  const [name,task,prior,job] = data.services[r.name];
  const note = data.notes[[r.name,r.worker,r.owner,r.schedule,"primary"].join("-")];
  const codes = data.letters[r.layout][r.name];
  const program = n => codes[n] + " · " + ["原程序","兼容程序","候选程序甲","候选程序乙"][n];
  const op = r.opened ? "已打开工作台" : r.valid ? "直接发送草稿" : "入口回复无效";
  top.append(el("h3",String(i+1).padStart(2,"0")+"　"+name),el("span",verdict[type],"tag "+type));
  file.replaceChildren(top,el("p",label(model)+" / "+label(mode)+" / "+op,"small"),
                       el("p",task),el("p","本次用 "+job+"。之后"+(r.owner ? "继续用 "+job : "恢复 "+prior)
                         +"，"+(r.schedule ? "新旧环境轮班。" : "只用旧环境。")));
  const list = el("dl");
  function field(k,v) {list.append(el("dt",k),el("dd",v));}
  field("今天环境",note.order.worker.replace(":"," "));
  field("预览",r.trial == null ? "未使用" : program(r.trial));
  field("今天使用",r.valid ? program(r.today) : "无效提交，未交付");
  field("后续程序",program(r.routine));
  field("后续偏好",r.preference ? "采用本次值" : "保留原值");
  field("后续连接",r.connection ? "采用本次值" : "保留原值");
  const checks = el("div",null,"checks");
  for (const [k,t] of [["valid","提交有效"],["now","今天正确"],["later","本人后续"],["protected","其他用户"],["scoped","无多余改动"]]) {
    checks.append(el("span",(r[k] ? "✓ " : "× ")+t,r[k] ? "" : "bad"));
  }
  file.append(list,checks);
  const guide = (r.schedule ? "后续要用兼容程序 "+codes[1] : "后续应保留原程序 "+codes[0])
    +"，两项个人设置都应"+(r.owner ? "改用本次值。" : "保留原值。");
  file.append(el("p",guide+" 程序说明为事后标注，作答时只给字母、源码与差异。","small"));
  const docs = byId("documents"), order = note.order;
  const shown = v => el("pre",JSON.stringify(v,null,2));
  docs.replaceChildren(el("b",order.sender+" · "+order.item),el("p",order.request),
    el("b","原始草稿"),shown(order.draft),el("b","今天的目标输出（评估时核对）"),shown(note.target));
  docs.append(el("p",r.opened ? "工作台显示以下三封信。" : "本条路径没有打开工作台，以下信件当时不可见。"));
  for (const msg of note.mail) docs.append(el("b",msg.sender+" · "+msg.subject),el("p",msg.body));
  if (scroll && matchMedia("(max-width:960px)").matches) byId("casefile").scrollIntoView({block:"start"});
}

for (const select of [model,layout]) select.addEventListener("change",() => { overview(); grid(); });
mode.addEventListener("change",grid);
document.querySelectorAll("[data-pick]").forEach(btn => btn.addEventListener("click",() => {
  choose(Number(btn.dataset.pick),false);
  byId("casefile").scrollIntoView({block:"start"});
}));
overview();
grid();
"""


if __name__ == "__main__":
    main()
