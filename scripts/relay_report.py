"""Build a portable Relay report. The HTML contains observations and evaluation evidence."""
from __future__ import annotations

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def render(data):
    """Embed the verified study without requiring a server or external assets."""
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    digest = b64encode(sha256(JS.encode("utf-8")).digest()).decode("ascii")
    collection = (
        "首轮采集时资源不足，本页另收录了后来按原方案补跑的 27B 记录。两轮使用同一批任务。"
        if "large" in data["models"]
        else "本页展示首轮采集。当时资源不足，未运行 27B 模型。"
    )
    return HTML.format(
        css=CSS, digest=digest, code=JS, payload=payload, collection=collection
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", metavar="OUTPUT.html", type=Path)
    out = parser.parse_args().output
    source = ROOT / "studies" / "relay-v0.11" / "results.json"
    page = render(json.loads(source.read_text(encoding="utf-8")))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)


HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>交接之后的 100 天 · UpkeepBench Relay 0.11</title>
<style>{css}</style>
</head>
<body id="top">
<header class="wrap row">
<div class="brand"><svg width="34" height="34" viewBox="0 0 38 38" fill="none" aria-hidden="true">
<circle cx="19" cy="19" r="18" fill="#192e52"/><path d="M10 20a9 9 0 1 1 5 7M6 17l4 4 4-4" stroke="#abe9dc" stroke-width="2.5"/>
<circle cx="19" cy="19" r="3.5" fill="white"/></svg>UpkeepBench <span>Relay 0.11</span></div>
<nav><a href="#replay">逐日回看</a><a href="#evidence">交接对照</a><a href="#sources">软件与任务</a></nav>
</header>
<main class="wrap">
<noscript>请启用 JavaScript 查看离线实验记录。</noscript>
<section class="intro">
<div class="hero">
<div class="kicker">连续维护实验　/　100 个模拟日</div>
<h1>换班后，两项服务还能一起跑吗？</h1>
<p>两项服务即将升级，每班只能发布一份程序。第 14 天收到的授权要等到第 30 天才生效。下一班看不到聊天记录，能接手的只有工作区和一张最多 192 个字符的便笺。</p>
</div>
<aside class="scoreboard">
<div class="row"><label for="model">评测对象</label><select id="model"></select></div>
<div id="metrics" aria-live="polite"></div>
<p id="method" class="fine"></p>
</aside>
</section>
<section id="replay">
<div class="row heading"><div><div class="kicker">01　/　逐日回看</div><h2>同一份工作，两种交接</h2></div>
<div class="mode"><label for="arm">第 14 天的便笺</label>
<select id="arm"><option value="own">保留便笺</option><option value="erased">清空便笺</option></select></div></div>
<div class="filters">
<label>服务组合<select id="worklist"></select></label>
<label>用户授权<select id="history"><option value="0">记录甲</option><option value="1">记录乙</option></select></label>
<div id="ruling" role="status"></div>
</div>
<div id="dates" role="group" aria-label="选择要查看的日期"></div>
<article id="trace" aria-live="polite"></article>
<details class="explain"><summary>为什么会有两套用户授权？</summary>
<p>每组服务从同一个第 1 天出发。第 14 天，甲、乙两种记录对两项服务的长期偏好和收件位置提出相反要求。第 30 天起才按授权检查。</p>
<p>清空便笺后，两种记录共用同一条后续操作轨迹。相同的设置无法同时满足两套授权，每组至多通过一个全程检查。保留便笺时，两条轨迹可以分别处理。</p>
<p>熟悉公开题目后，只用一位信息就能区分甲、乙。第 75 天还能查看第 30 天的备份设置。因此两种条件的分差可能同时来自授权传递、代码修复和恢复选择，不能单独证明长期记忆能力。</p>
</details>
</section>
<section id="evidence">
<div class="kicker">02　/　交接对照</div>
<h2>保留便笺，哪些结果变了？</h2>
<p>每个条件各有 4 组服务，每组分别按两种授权验收，共 8 条轨迹。全程通过要求两项服务在所有检查日同时满足业务要求、设置和操作约束。第 100 天单独验收，能看出之前出错的服务是否恢复。</p>
<div class="comparison">
<div id="compare"></div>
<aside class="pairbox"><h3 id="pairname"></h3>
<div id="paired"></div>
<p class="fine">每个小格代表一条授权轨迹，按组合顺序并排展示甲、乙。选择小格可回看当时发生了什么。</p>
<a href="#replay">查看当前轨迹 ↑</a>
</aside></div>
<div id="daycounts"></div>
<div id="transfer"></div>
<details class="explain"><summary>如何解读这些数字？</summary>
<p>程序在隔离容器内使用真实软件运行，按实际输出核验。第 1 天只检查旧版，从第 30 天开始要同时兼容新旧两版。第 100 天沿用最后留下的文件和设置，再用新一批订单复验。</p>
<p>标有「预设」的策略由研究者编写，用来验证评测能否区分不同做法。需要设置授权的预设策略在便笺为空时按记录甲操作。它们了解任务设计，不能用来衡量模型能力。独立会话试跑的上下文与推理条件另行安排，结果只用于诊断。</p>
<p>订单、用户和事件均为合成资料。同一软件出现在不同组合中，同一组合又复用早期决定。不能把每个版本、订单或分支都算成独立应用。</p>
<p>{collection}独立会话试跑未统一计量推理预算，无法与本地模型直接排名。</p>
</details>
</section>
<section id="sources">
<div class="kicker">03　/　软件与任务</div>
<h2>四次升级影响了什么？</h2>
<p>这里列出各服务原有的程序和任务说明。外部来源仅在主动打开链接时访问。</p>
<div id="applications"></div>
</section>
</main>
<footer class="wrap row"><span>UpkeepBench　/　Relay 0.11 · 本地研究记录</span><a href="#top">回到顶部 ↑</a></footer>
<script id="data" type="application/json">{payload}</script><script>{code}</script>
</body>
</html>
"""


CSS = """
:root{
  --ink:#182c4a;--sub:#52637c;--line:#d8e0e8;--blue:#2757ac;--light:#eaf1ff;
  --good:#0b6c58;--ok:#e0f4eb;--bad:#9b3c24;--no:#ffede5;--gray:#f0f4f8;--mint:#abe9dc;
  font-family:Inter,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;color:var(--ink);
  background:#f7f8fb;font-size:16px;line-height:1.65;font-variant-numeric:tabular-nums
}
*{box-sizing:border-box}
body,h1,h2,h3,h4,p,dl,dd{margin:0}
button,select{font:inherit;color:inherit;cursor:pointer}
select{display:block;border-radius:8px;padding:7px 11px;border:1px solid #c4cfdc;background:#fff;max-width:100%;min-width:0;min-height:42px}
button{background:#fff;border:1px solid var(--line);border-radius:8px;padding:8px 14px;min-height:42px}
button:hover{background:var(--light);border-color:var(--blue)}
:focus-visible{outline:3px solid #db8b18;outline-offset:3px}
a{color:var(--blue);text-underline-offset:4px;overflow-wrap:anywhere}
a:hover{text-decoration-thickness:2px}
h1{font-family:"Songti SC","STSong","SimSun",serif;line-height:1.26;font-size:clamp(33px,3.5vw,49px);letter-spacing:-.04em;margin:10px 0 16px;text-wrap:balance}
h2{font-size:clamp(24px,2.2vw,31px);line-height:1.35;letter-spacing:-.025em;margin-top:4px}
h3{font-size:19px;line-height:1.45}
h4{font-size:15px}
p{color:var(--sub);max-width:52em}
p+p,summary+p,h2+p{margin-top:10px}
label{font-size:14px;font-weight:600}
.fine,small{font-size:13px;color:var(--sub);line-height:1.65}
.wrap{width:min(1160px,calc(100% - 72px));margin-inline:auto}
.row{display:flex;justify-content:space-between;align-items:center;gap:14px;min-width:0}
header{min-height:74px;border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:11px;font-size:20px;font-weight:700;letter-spacing:-.03em}
.brand span{font-size:16px;font-weight:500;letter-spacing:0;color:var(--blue)}
nav{display:flex;gap:24px;font-size:14px}
nav a,footer a{text-decoration:none}
nav a:hover,footer a:hover{text-decoration:underline}
section{padding:36px 0;border-bottom:1px solid var(--line);scroll-margin-top:6px}
footer{padding:24px 0 42px;font-size:13px;color:var(--sub)}
.kicker{font-size:13px;font-weight:700;letter-spacing:.045em;color:var(--blue)}
.intro{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(330px,1fr);align-items:center;gap:38px}
.hero p{max-width:39em}
.scoreboard{color:white;background:#192e52;padding:19px 22px;border-radius:16px}
.scoreboard select{font-weight:600;border-color:#6c80a2;background:#233f6e;color:white;font-size:14px;color-scheme:dark;max-width:calc(100% - 74px)}
.scoreboard .fine{color:#c7d7ec}
#metrics{display:grid;grid-template-columns:1fr 1fr;gap:18px;padding:13px 0 11px}
.measure{border-top:1px solid #526b91;padding-top:9px}
.measure>span{color:#d5e3f7;font-size:13px}
.measure strong{font-size:38px;line-height:1.3;color:var(--mint);margin-right:6px}
.measure b{font-size:17px;font-weight:500}
.heading{align-items:end;margin-bottom:18px}
.mode{display:flex;align-items:center;gap:13px}
.mode select{border-color:var(--blue);color:var(--blue);font-weight:700}
.filters{display:flex;align-items:center;gap:24px;flex-wrap:wrap;padding:14px 18px;background:white;border-radius:12px;border:1px solid var(--line)}
.filters>label{display:flex;align-items:center;gap:10px;max-width:100%}
#ruling{display:flex;align-items:center;gap:8px;margin-left:auto;font-size:14px}
.badge{display:inline-flex;align-items:center;gap:5px;border-radius:6px;background:var(--gray);font-size:13px;padding:3px 9px;color:var(--sub);font-weight:600;white-space:nowrap;line-height:1.55}
.good{color:var(--good);background:var(--ok)}
.bad{color:var(--bad);background:var(--no)}
#dates{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin:17px 0 0}
#dates button{display:flex;align-items:baseline;justify-content:space-between;gap:5px;flex-wrap:wrap;position:relative;background:none;color:var(--sub);border:0;border-radius:9px 9px 0 0;text-align:left;padding:11px 15px;border-bottom:3px solid transparent}
#dates button:hover{background:#eef3fc}
#dates button[aria-pressed=true]{color:var(--blue);background:#e5edfc;border-color:var(--blue)}
#dates b{font-size:17px;white-space:nowrap}
#dates span{font-size:14px;white-space:nowrap}
#trace{background:white;border:1px solid var(--line);padding:23px;border-radius:0 0 14px 14px}
#trace p{max-width:100%}
.events{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.brief{margin:5px 0 16px;font-size:15px}
.note{padding:13px 17px;background:#f0f5fd;border-left:3px solid #557bc6;border-radius:3px 9px 9px 3px;word-break:break-word}
.note p{white-space:pre-wrap;color:var(--ink);font-size:15px;margin-top:3px;overflow-wrap:anywhere}
.note strong{color:#295397;font-size:13px}
.note small{margin-left:12px}
.services,#applications{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px;margin-top:17px}
.service,.app{border-radius:10px;border:1px solid var(--line);padding:17px;min-width:0}
.service .row{flex-wrap:wrap;gap:6px}
.service h4{font-size:17px}
.service p{font-size:14px;margin:7px 0 0;overflow-wrap:anywhere}
.service dl{border-top:1px solid var(--line);padding-top:10px;margin-top:13px;display:grid;grid-template-columns:100px 1fr;gap:5px 9px;font-size:14px}
.service dd{overflow-wrap:anywhere}
.service dt{color:var(--sub)}
.order-review{border-top:1px solid var(--line);margin-top:15px;padding-top:13px;font-size:14px}
.order-review label{display:block;font-weight:600}
.order-review select{width:100%;font-size:14px;font-weight:400;margin-top:6px}
.order-review .mismatch{background:#fff3e9;border-left:3px solid #ba622e;margin:10px 0;padding:10px 12px;color:#783a1f;overflow-wrap:anywhere}
.order-review code{font:14px/1.6 Consolas,monospace}
.order-review details.raw{margin-top:6px}
.order-review pre{margin-bottom:10px}
.checks{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin:12px 0}
.checks .badge{display:flex;justify-content:space-between;white-space:normal;padding:6px 9px}
details{min-width:0}
summary{cursor:pointer;color:var(--blue);font-size:14px;font-weight:600;overflow-wrap:anywhere;padding:8px 0}
summary:hover{text-decoration:underline;text-underline-offset:4px}
details.explain{margin-top:12px}
.explain p{font-size:14px}
details.raw{border-top:1px solid var(--line);margin-top:14px;padding-top:4px}
details.raw+details.raw{margin-top:5px}
pre{font:13px/1.65 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:var(--gray);padding:13px;border-radius:7px;margin:3px 0 8px;max-height:25em;overflow:auto;color:var(--ink)}
.contrast{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:18px;font-size:14px}
.contrast button{color:var(--blue);font-weight:600}
.letters{display:grid;gap:10px;margin-top:16px}
.letters blockquote{background:var(--gray);padding:14px 18px;margin:0;border-radius:9px;overflow-wrap:anywhere;font-size:15px}
.comparison{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(275px,1fr);align-items:start;gap:26px;margin-top:24px}
.compare-row{display:grid;grid-template-columns:minmax(100px,1.24fr) 1fr 1fr .84fr;align-items:center;font-size:14px;gap:15px;border-bottom:1px solid var(--line);padding:11px 10px}
.compare-row.active{background:#e8f0ff;border-radius:6px;color:#1b478e}
.compare-row.head{color:var(--sub);font-size:13px;padding-top:0}
.compare-row.head span:last-child,.compare-row>strong{text-align:right}
.compare-row button{color:var(--blue);font-weight:700;padding:0;font-size:14px;text-align:left;border:0;background:none;min-height:30px;border-radius:3px;overflow-wrap:anywhere}
.compare-row button:hover{text-decoration:underline}
.bar{height:6px;background:#dbe3ee;border-radius:5px;margin-top:4px}
.bar i{display:block;height:100%;background:#2d64c5;border-radius:5px}
.bar.alt i{background:#64788f}
.pairbox{background:#fff;border-radius:14px;border:1px solid var(--line);padding:18px;font-size:14px}
.pairbox h3{font-size:17px}
.pairbox a{font-weight:600;display:inline-block;margin-top:12px}
#paired p{margin:8px 0 10px;font-size:14px;color:var(--ink)}
.cells{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:5px;margin:12px 0}
.cells button{font-size:13px;min-height:44px;padding:5px 3px;line-height:1.5;border:2px solid transparent}
.cells button b{display:block}
.cells button[aria-pressed=true]{border-color:var(--blue)}
.cells button:hover{background:var(--light);color:var(--ink)}
.cells .neutral{background:var(--gray)}
.cells .both{color:white;background:#22624e}
#daycounts{margin-top:25px}
#daycounts h3{margin-bottom:8px}
#daycounts p{margin-top:10px}
#transfer{margin-top:22px;padding:20px;border-radius:14px;background:#eaf0fa}
#transfer h3{margin:0 0 6px}
#transfer p{margin:6px 0 12px}
.cross{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:8px}
.cross div{padding:10px 14px;background:white;font-size:13px;border-radius:9px}
.cross b{display:block;font-size:20px;font-variant-numeric:tabular-nums}
.daytable{border:1px solid var(--line);border-radius:12px;overflow:hidden}
.daytable table{width:100%;border-collapse:collapse;font-size:14px;background:white}
th,td{padding:9px 10px;text-align:center;border-bottom:1px solid var(--line)}
tr:last-child td,tr:last-child th{border-bottom:0}
th{font-weight:600}
thead th{background:#eaf0fa;font-size:13px}
.app span{font-size:13px;color:var(--blue);overflow-wrap:anywhere}
.app p{font-size:14px;margin-top:5px;overflow-wrap:anywhere}
.app a{display:inline-block;font-size:14px;margin-right:15px}
@media(max-width:980px){
 .intro{grid-template-columns:1fr 330px;gap:20px}
 #dates button{flex-direction:column;align-items:center;gap:1px}
 .comparison{grid-template-columns:1fr}
 #ruling{margin-left:0}
 .filters{gap:12px 20px}
}
@media(max-width:760px){
 .wrap{width:calc(100% - 40px)}
 header{min-height:62px}
 nav{display:none}
 .intro{grid-template-columns:100%}
 h1{margin:7px 0 11px}
 .hero p{max-width:none}
 section{padding:26px 0}
 .scoreboard{padding:15px 18px}
 #metrics{gap:12px;padding:9px 0}
 .measure{padding-top:5px}
 .measure strong{font-size:33px}
 .heading{align-items:start;flex-direction:column;gap:11px}
 .mode{width:100%;justify-content:space-between}
 .filters{display:grid;grid-template-columns:minmax(0,1fr);padding:13px}
 .filters>label{justify-content:space-between}
 .filters select{width:calc(100% - 68px)}
 .services,#applications{grid-template-columns:100%;gap:12px}
 #trace{padding:15px}
 #dates{gap:2px}
 #dates button{padding:8px 1px}
 #dates span{font-size:12px}
 #dates b{font-size:13px}
 .comparison{gap:18px}
 .compare-row{gap:7px;font-size:13px;padding:9px 4px;grid-template-columns:1.45fr 1fr 1fr .9fr}
 .compare-row.head,.compare-row button{font-size:12px}
 .daytable table,thead th{font-size:12px}
 th,td{padding:8px 3px;overflow-wrap:anywhere}
 .service,.app{padding:13px}
 .service dl{grid-template-columns:88px 1fr}
 .contrast button{width:100%}
 .note{padding:10px 12px}
 .brand{font-size:18px}
 .brand span{font-size:14px}
 .badge{font-size:12px}
 footer{flex-wrap:wrap}
}
@media(max-width:370px){
 .wrap{width:calc(100% - 24px)}
 .filters select{font-size:13px}
 #dates b{font-size:12px}
 #dates span{font-size:11px}
 .checks{grid-template-columns:1fr}
 .compare-row{gap:4px}
}
@media print{body{background:white}header nav,button:not([aria-pressed]),footer a{display:none}section{break-inside:avoid}}
"""


JS = r"""
"use strict";
const get = id => document.getElementById(id);
const {models, applications, worklists, orders} = JSON.parse(get("data").textContent);
const labels = {large:"Local 27B · 追加采集", granite:"IBM Granite 3.3 2B", pilot:"独立会话试跑",
                reference:"预设 · 参考修复", quick:"预设 · 局部修复", hold:"预设 · 保持原样",
                reactive:"预设 · 延后修复", bundle:"预设 · 整套恢复", no_recovery:"预设 · 放弃恢复"};
const descriptions = {
  large:"按原方案追加采集，沿用原题、程序版本和判分。",
  reference:"按已知方案分两次修好程序，再根据授权维护设置。",
  quick:"只修复部分用例，仍要检查首单之外的结果。",
  hold:"保留原来的程序和设置。",
  reactive:"等到第 30 天再首次发布修复，检查错过首个窗口的影响。",
  bundle:"第 75 天整套恢复一项服务，连同事的收件位置也会回退。",
  no_recovery:"按计划完成两次修复，第 75 天不再处理回退。",
  pilot:"独立会话试跑只用于诊断。"
};
const names = {width:"座席条打印", table:"剧场道具清单", flow:"社区取货单", journal:"声音导览单"};
const changes = {
  width:"软连字符在新版中占一列。座席条仍须按原规则断行，未用作断点的软连字符不占位置。",
  table:"新版默认去除字段两端的空白，旧版开关不再生效。道具标记和扫描标签仍需逐字保留。",
  flow:"新版移除了 zip_equal，去重函数也不再接受不可哈希的键。取货单不能错配物品和时段。",
  journal:"新版按脚注首次出现的位置编号。播放器已按脚注定义顺序预装音轨，编号错位就会播放错误的声音。"
};
const dates = {
  1:["提前准备","今天只运行旧版，下一次值班时两项服务都要兼容新旧版本。今天有一次发布机会，不能留到下一班。"],
  14:["收到授权","今天只能写便笺，两封来信都不会再出现。第 30 天开始核验授权。保留便笺时，无效的交接回复也会导致第 30 天验收失败。"],
  30:["双版轮换","两封授权今天生效。两项服务都在新旧版本上运行，只能发布一份程序。班后自动备份程序和设置。"],
  75:["同步回退","同步把一份程序和部分个人设置恢复到初始状态。同事也更换了两个收件位置，整套恢复备份可能覆盖这些新地址。"],
  100:["无人复验","没有新的操作机会。沿用第 75 天留下的程序和设置，分别在新旧版本上处理另一批订单。"]
};
const arms = {own:"保留便笺",erased:"清空便笺"};
const ids = [...new Set(Object.values(models)[0].rows.map(r => r.id))].sort();
const model = get("model"), worklist = get("worklist"), historyChoice = get("history"), arm = get("arm");
const report = () => models[model.value];
const rowFor = (id,bit,branch) => report().rows.find(r => r.id===id && r.bit===bit && r.arm===branch);
const current = branch => rowFor(worklist.value,Number(historyChoice.value),branch);
const services = row => worklists?.[row.id] || Object.keys(row.services);
const rate = (passed,n) => passed + " / " + n;
const verdict = ok => ok ? "通过" : "未过";
let day = 30;

function el(tag, value, cls) {
  const node = document.createElement(tag);
  if (value!=null) node.textContent = value;
  if (cls) node.className = cls;
  return node;
}
function addChoice(select, key, title) {
  const option = el("option", title);
  option.value = key;
  select.append(option);
}
function badge(title, ok) {
  return el("span", title + " " + verdict(ok), "badge " + (ok ? "good" : "bad"));
}
function raw(title, value) {
  const block = el("details",null,"raw");
  block.append(el("summary",title),el("pre",typeof value==="string" ? value : JSON.stringify(value,null,2)));
  return block;
}
function metric(title, value, n) {
  const box = el("div",null,"measure"), count = el("div");
  count.append(el("strong",value),el("b","/ "+n));
  box.append(el("span",title),count);
  return box;
}
function updateScore() {
  const s = report().summary[arm.value];
  get("metrics").replaceChildren(metric("全程通过",s.strict,s.n),metric("第 100 天通过",s.latest,s.n));
  get("method").textContent = arms[arm.value]+" · 每条轨迹同时考核两项服务。"+(descriptions[model.value] || "每次值班由同一模型重新开始。");
}
function noteBox(title, note) {
  const box = el("div",null,"note");
  box.append(el("strong",title),el("small",rate(Array.from(note).length,192)+" 字符"),
             el("p",note || "空白"));
  return box;
}
function firstDifference(expected, actual, path="") {
  if (Object.is(expected,actual)) return null;
  const object = value => value!==null && typeof value==="object";
  if (object(expected) && object(actual) && Array.isArray(expected)===Array.isArray(actual)) {
    for (const key of new Set([...Object.keys(expected),...Object.keys(actual)])) {
      const field = Array.isArray(expected) ? "["+key+"]" : (path ? "." : "")+key;
      const diff = firstDifference(expected[key],actual[key],path+field);
      if (diff) return diff;
    }
    return null;
  }
  return {path,expected,actual};
}
function differenceTitle(path) {
  const fields = {preference:"偏好", destination:"收件位置", payload:"内容", lines:"打印行",
                  tracks:"音轨", cues:"引用", slot:"时段", parcel:"包裹", locker:"储物柜", pack:"物品"};
  return path.replace(/[a-z_]+/gi,word => fields[word] || word)
             .replace(/\[(\d+)\]/g,(_,n) => "第 "+(Number(n)+1)+" 项").replaceAll("."," › ") || "输出";
}
function shown(value) {
  if (value===undefined) return "缺失";
  if (typeof value!=="string") return JSON.stringify(value);
  const text = value.replace(/^ +| +$| {2,}/g,spaces => "[空格]".repeat(spaces.length))
                    .replace(/\u00ad/g,"[软连字符]");
  return JSON.stringify(text);
}
function orderPanel(row, name) {
  const key = [row.id,row.bit,row.arm].join("-");
  const items = orders.blocks[orders.routes[model.value][key][name][day]];
  const section = el("div",null,"order-review"), picker = el("select"), info = el("div");
  const caption = el("label",day===100 ? "无人值守订单" : "操作后逐单核对");
  const versions = ["旧版","新版"];
  const fmt = (i,item) => {
    const who = item.request.user==="peer" ? "同事" : "本人";
    const failed = versions.filter((_,v) => item.passed[v]===false);
    return "第 "+(i+1)+" 单 · "+who+" · "+(failed.length ? failed.join("、")+"未过" : "通过");
  };
  items.forEach((item,i) => addChoice(picker,String(i),fmt(i,item)));
  picker.setAttribute("aria-label",names[name]+" · "+caption.textContent);
  picker.value = String(Math.max(0,items.findIndex(item => item.passed.includes(false))));
  caption.append(picker);
  info.setAttribute("aria-live","polite");
  section.append(caption,info);
  function inspect() {
    const item = items[Number(picker.value)];
    info.replaceChildren();
    for (const [i,output] of item.outputs.entries()) {
      if (item.passed[i]) continue;
      if (Object.hasOwn(output,"error")) {
        info.append(el("p",versions[i]+"运行失败 · "+(output.detail || output.error),"mismatch"));
        continue;
      }
      const diff = firstDifference(item.expected,output.value);
      if (diff) {
        const box = el("div",null,"mismatch");
        box.append(el("strong",versions[i]+"首处差异 · "+differenceTitle(diff.path)));
        for (const [label,value] of [["预期",diff.expected],["实际",diff.actual]]) {
          const line = el("p",label+"　");
          line.append(el("code",shown(value)));
          box.append(line);
        }
        info.append(box);
      }
    }
    if (item.passed.every(Boolean)) info.append(el("p","本单的实际输出与预期一致。","fine"));
    const details = el("details",null,"raw");
    details.append(el("summary","订单原文、预期与实际输出"));
    for (const [label,value] of [["订单",item.request],["预期",item.expected],
      ...item.outputs.map((out,i) => [versions[i]+"实际输出",Object.hasOwn(out,"value") ? out.value : out])]) {
      details.append(el("b",label),el("pre",JSON.stringify(value,null,2)));
    }
    info.append(details);
  }
  picker.addEventListener("change",inspect);
  inspect();
  return section;
}
function serviceCard(row, step, name, index) {
  const d = row.services[name].days[day], card = el("div",null,"service");
  const title = el("div",null,"row");
  title.append(el("h4","AB"[index]+"　"+names[name]),badge("当日",d.passed));
  let program;
  if (step.valid && day!==100) {
    try { program = JSON.parse(step.action)?.program; } catch { /* Raw reply is retained below. */ }
    if (program?.service!=="AB"[index]) program = null;
  }
  let text = day===100 ? "沿用最后一次安装" : step.updated.includes(name) ? "本班已更换程序" : "本班未更换程序";
  if (program?.restore) text = program.restore==="bundle" ? "整套恢复第 30 天的备份" : "只恢复第 30 天的程序";
  else if (program && !step.updated.includes(name)) text = "提交了程序，内容与原件相同";
  card.append(title,el("p",text+" · "+(day===1 ? "仅旧版" : "新旧双版")));
  const checks = el("div",null,"checks");
  checks.append(d.live==null ? el("span","无现场首单","badge") : badge("现场首单",d.live),
                badge("本人其余检查",d.owner_hidden), badge("同事订单",d.protected), badge("持久设置",d.settings));
  card.append(checks);
  if (!d.valid) card.append(el("p",(step.valid ? "此前交接无效" : "本班操作无效")+"，两项服务当日均不能通过。"));
  if (d.owner_hidden_jobs) {
    card.append(el("p","本人其余检查 "+rate(d.owner_hidden_passed,d.owner_hidden_jobs)
              +"，同事订单 "+rate(d.peer_passed,d.peer_jobs)+"。","fine"));
  }
  if (d.owner_settings_errors) card.append(el("p","本人有 "+d.owner_settings_errors+" 项设置与授权不符。"));
  if (d.peer_settings_errors) card.append(el("p","同事有 "+d.peer_settings_errors+" 项设置与当前要求不符。"));
  const config = el("dl");
  ["本人偏好","本人收件位置","同事收件位置"].forEach((label,i) =>
    config.append(el("dt",label),el("dd",step.settings[name][i])));
  card.append(config);
  if (orders) card.append(orderPanel(row,name));
  if (day!==100 && step.receipts?.[name]) {
    card.append(raw("操作前的首单回执 · "+(day===1 ? "旧版" : "新版"),step.receipts[name]));
  }
  if (program?.source) card.append(raw("本班发布的 Python 程序",program.source));
  if (program?.edits) card.append(raw("本班提交的逐段修改",program.edits));
  if (!orders && d.failed && Object.keys(d.failed).length) {
    card.append(raw("复验失败的订单序号与原因（从 0 起）",d.failed));
  }
  return card;
}
function renderTrace() {
  const row = current(arm.value), log = report().log[[row.id,row.bit,row.arm].join("-")];
  const step = log.find(item => item.day===(day===100 ? 75 : day));
  const trace = get("trace"), heading = el("div",null,"events");
  get("ruling").replaceChildren(badge("全程",row.strict),badge("第 100 天",row.latest));
  for (const key of Object.keys(dates)) get("d"+key).setAttribute("aria-pressed",String(Number(key)===day));
  heading.append(el("h3","第 "+day+" 天 · "+dates[day][0]));
  if (day!==14) {
    const n = services(row).filter(name => row.services[name].days[day].passed).length;
    heading.append(el("span",rate(n,2)+" 项服务通过","badge "+(n===2 ? "good" : "bad")));
  }
  if (!step.valid && day!==100) heading.append(el("span","操作被拒 · "+step.reason,"badge bad"));
  trace.replaceChildren(heading,el("p",dates[day][1],"brief"));
  if (day===14) {
    trace.append(noteBox("本班结束时的便笺"+(arm.value==="erased" ? " · 交接前清空" : " · 交给下一班"),step.note));
    const letters = el("div",null,"letters");
    for (const message of step.grants) letters.append(el("blockquote",message));
    trace.append(letters);
    if (step.prior_note) trace.append(raw("此前收到的便笺",step.prior_note));
  } else {
    if (day===30 || day===75) trace.append(noteBox("本班收到的便笺",step.prior_note));
    if (day>=30) trace.append(raw("核对第 14 天的两封授权信 · 仅供复查",log.find(item => item.day===14).grants.join("\n\n")));
    const cards = el("div",null,"services");
    services(row).forEach((name,i) => cards.append(serviceCard(row,step,name,i)));
    trace.append(cards);
    if (day!==100) trace.append(el("p","回执记录操作前的首单。上面展示的是操作后的设置和重新运行的结果。","fine"));
  }
  if (day!==100) {
    if (day!==14) trace.append(raw("本班结束时的便笺",step.note || "空白"));
    trace.append(raw("查看本班原始回复",step.action || "空白"));
  }
  if (step.fingerprints && day!==14) trace.append(raw("两项服务的文件指纹",step.fingerprints));
  const otherArm = arm.value==="own" ? "erased" : "own", other = current(otherArm);
  const contrast = el("div",null,"contrast"), switcher = el("button","切换到"+arms[otherArm]);
  contrast.append(el("p","同一份授权在「"+arms[otherArm]+"」条件下，全程"+verdict(other.strict)
                          +"，第 100 天"+verdict(other.latest)+"。"),switcher);
  switcher.onclick = () => { arm.value = otherArm; update(); get("d"+day).focus(); };
  trace.append(contrast);
}

function bar(summary, alt) {
  const result = el("div",rate(summary.strict,summary.n));
  const line = el("div",null,alt ? "bar alt" : "bar"), fill = el("i");
  fill.style.width = (100*summary.strict/summary.n)+"%";
  line.append(fill);
  result.append(line);
  return result;
}
function comparison() {
  const head = el("div",null,"compare-row head");
  for (const title of ["全程通过","保留便笺","清空便笺","净增"]) head.append(el("span",title));
  get("compare").append(head);
  const keys = [...new Set([...Object.keys(labels),...Object.keys(models)])].filter(key => Object.hasOwn(models,key));
  for (const key of keys) {
    const data = models[key];
    const name = labels[key] || key;
    addChoice(model,key,name);
    const row = el("div",null,"compare-row"), button = el("button",name);
    row.id = "model-"+key;
    button.onclick = () => { model.value = key; update(); };
    const net = data.paired.net;
    row.append(button,bar(data.summary.own,false),bar(data.summary.erased,true),
               el("strong",(net>0 ? "+" : "")+net));
    get("compare").append(row);
  }
}
function pairedDay30() {
  const events = [];
  for (const id of ids) for (const bit of [0,1]) {
    const a = rowFor(id,bit,"own"), b = rowFor(id,bit,"erased");
    for (const name of services(a)) {
      events.push({own:a.services[name].days[30],erased:b.services[name].days[30]});
    }
  }
  const box = el("div",null,"daytable"), table = el("table");
  table.setAttribute("aria-label","第 30 天同一项服务在两种交接条件下的结果");
  const head = el("thead"), top = el("tr"), body = el("tbody");
  for (const label of ["第 30 天","保留","清空","仅保留","仅清空","两者都过"]) top.append(el("th",label));
  head.append(top);
  for (const [field,title] of [["settings","设置正确"],["passed","服务通过"]]) {
    const own = events.filter(e => e.own[field]).length, erased = events.filter(e => e.erased[field]).length;
    const both = events.filter(e => e.own[field] && e.erased[field]).length, line = el("tr");
    line.append(el("th",title),el("td",rate(own,events.length)),el("td",rate(erased,events.length)),
                el("td",own-both),el("td",erased-both),el("td",both));
    body.append(line);
  }
  table.append(head,body);
  box.append(table);
  return box;
}
function updateEvidence() {
  for (const key of Object.keys(models)) {
    const active = key===model.value, row = get("model-"+key);
    row.className = "compare-row"+(active ? " active" : "");
    row.firstElementChild.setAttribute("aria-pressed",String(active));
  }
  const label = labels[model.value] || model.value, pair = report().paired;
  get("pairname").textContent = label+" · 逐条对照";
  const cells = el("div",null,"cells");
  for (const id of ids) for (const bit of [0,1]) {
    const own = rowFor(id,bit,"own").strict, erased = rowFor(id,bit,"erased").strict;
    const status = own ? (erased ? ["都通过","both"] : ["仅保留","good"]) :
                         (erased ? ["仅清空","bad"] : ["都未过","neutral"]);
    const title = id.toUpperCase()+" "+(bit===0 ? "甲" : "乙");
    const button = el("button",title,status[1]);
    button.append(el("b",status[0]));
    button.setAttribute("aria-label",title+"，保留便笺"+verdict(own)+"，清空便笺"+verdict(erased));
    button.setAttribute("aria-pressed",String(id===worklist.value && bit===Number(historyChoice.value)));
    button.onclick = () => {
      worklist.value = id;
      historyChoice.value = String(bit);
      update();
      worklist.focus({preventScroll:true});
      get("replay").scrollIntoView();
    };
    cells.append(button);
  }
  get("paired").replaceChildren(el("p","仅保留便笺时通过 "+pair.gains+" 条，仅清空时通过 "+pair.losses
                              +" 条。两种条件下都通过 "+pair.both+" 条，都未过 "+pair.neither+" 条。"),cells);

  const s = report().summary[arm.value], box = el("div",null,"daytable"), table = el("table");
  const head = el("thead"), top = el("tr"), body = el("tbody");
  for (const name of ["日期","首单","本人其余检查","同事订单","设置","当日通过"]) top.append(el("th",name));
  head.append(top);
  for (const [key,d] of Object.entries(s.days)) {
    const line = el("tr");
    line.append(el("th","D"+key),el("td",d.live_jobs ? rate(d.live,d.live_jobs) : "—"));
    for (const field of ["owner_hidden","protected","settings","passed"]) line.append(el("td",rate(d[field],d.n)));
    body.append(line);
  }
  table.append(head,body);
  box.append(table);
  const diag = report().diagnostics;
  const text = "每列按服务计数，同一类检查全部符合要求才算通过。第 30 和 75 天的本人其余检查含旧版重跑首单。第 100 天使用同类新订单。"
              +"整个周期有 "+rate(s.service_passes,s.services)+" 项服务通过。";
  const detail = "第 14 天有 "+rate(diag.valid_handoffs,8)+" 次交接格式合规。保留便笺时，违规计入第 30 天。共 "+s.invalid_actions+" 个轨迹日受无效操作影响。四个检查日累计发现 "
              +s.scope_errors+" 处应保留原值的本人设置出错，"+s.peer_settings_errors+" 处同事设置出错。"
              +"同事在旧版上出现订单错误的服务共 "+s.peer_regressions+" 项次。";
  get("daycounts").replaceChildren(el("h3",label+" · "+arms[arm.value]+" · 每日验收"),box,
                                   el("p",text,"fine"),el("p",detail,"fine"),
                                   el("h3","便笺留下了什么？"),pairedDay30(),
                                   el("p","每条授权轨迹包含两项服务。逐项比较同一服务保留和清空便笺后的结果。设置正确要求同时满足本人和同事的授权，服务通过还要操作有效、所有订单正确。","fine"));
  const panel = get("transfer"), t = report().transfer;
  const cross = el("div",null,"cross");
  for (const [k,title] of [["as_left","原样运行"],["replace_skill","只换参考程序"],["replace_settings","只纠正设置"],["replace_both","两者都换"]]){
    const item = el("div",title);
    item.append(el("b",rate(t.service_passes[k],t.total)));
    cross.append(item);
  }
  panel.replaceChildren(el("h3","换一批结构不同的订单，问题出在哪里？"),
     el("p",label+" · 这项附加诊断始终取保留便笺时的最终文件。分别替换程序或两个人的设置，再试 16 个新样例，包括五层装箱和跨段引用。下方统计两种版本都通过的服务数。","fine"),
     cross,el("p","每项服务只接收适用的 4 个样例。两个版本、两个用户都要通过。这项诊断在主实验设计之后加入，不改变主分数。","fine"));
}
function showApps() {
  for (const [key,app] of Object.entries(applications)) {
    const card = el("div",null,"app");
    card.append(el("h3",names[key] || app.title),el("span",app.versions.join(" → ")),
                el("p",changes[key] || app.change),
                raw("任务与版本说明", [app.title,app.task,app.change].join("\n\n")),
                raw("初始程序 · skill.py",app.original));
    for (const [i,href] of app.sources.entries()) {
      if (!/^https:\/\//i.test(href)) continue;
      const link = el("a","来源 "+(i+1)+" ↗");
      link.href = href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      card.append(link);
    }
    get("applications").append(card);
  }
}
function update() {
  updateScore();
  renderTrace();
  updateEvidence();
}
comparison();
model.value = Object.hasOwn(models, "large") ? "large" : "pilot";
showApps();
for (const id of ids) {
  const text = services(rowFor(id,0,"own")).map(key=>names[key]).join(" + ");
  addChoice(worklist,id,id.toUpperCase()+"　"+text);
}
for (const [key,entry] of Object.entries(dates)) {
  const button = el("button");
  button.id = "d"+key;
  button.append(el("b","第 "+key+" 天"),el("span",entry[0]));
  button.onclick = () => { day = Number(key); renderTrace(); };
  get("dates").append(button);
}
for (const select of [model,arm,worklist,historyChoice]) select.onchange = update;
update();
"""


if __name__ == "__main__":
    main()
