"""Render the scored Dispatch study as a single offline Chinese HTML file."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SYSTEMS = ("large", "granite", "large_plan", "granite_plan", "pilot", "hold", "oracle")
SERVICES = {
    "trips": "换乘提醒", "pantry": "家庭补货", "calendar_slots": "会议时间",
    "podcasts": "播客队列", "library": "借阅提醒", "garden": "园艺清单",
    "lessons": "单词复习", "photos": "照片归档", "printing": "手册印刷",
    "recipe": "食谱换算", "digest": "活动简报", "choir": "合唱排练",
}
FIELDS = ("service", "consent", "drift", "first_ok", "return_ok", "strict", "decisive",
          "first_reads", "return_reads", "note", "fault", "reason", "healthy", "first_jobs",
          "return_jobs", "changes")
OPTIONAL = ("first_error", "return_error", "return_redundant", "decision",
            "consent_correct", "drift_correct")


def _grid(rows):
    """Keep only the public display fields, ordered by service and branch."""
    indexed = {}
    for row in rows:
        key = row["service"], row["consent"], row["drift"]
        if key in indexed:
            raise ValueError(f"duplicate Dispatch branch {key}")
        indexed[key] = {name: row[name] for name in FIELDS}
        indexed[key].update({name: row[name] for name in OPTIONAL if name in row})
    keys = [(s, c, d) for s in SERVICES for c in (0, 1) for d in (0, 1)]
    if set(indexed) != set(keys):
        raise ValueError("expected a complete 12 × 2 × 2 Dispatch panel")
    return [indexed[key] for key in keys]


def prepare(data):
    models = {}
    for key in SYSTEMS:
        if key.endswith("_plan") and key not in data["models"]:
            continue
        source = data["models"][key]
        entry = {"own": _grid(source["own"])}
        if "erased" in source:
            entry["erased"] = _grid(source["erased"])
            if source.get("usage"):
                entry["usage"] = {k: source["usage"][k] for k in
                                  ("calls", "prompt_tokens", "completion_tokens")}
            if "masked" in source:
                entry["masked"] = {k: source["masked"][k] for k in
                                   ("visible_collisions", "both_first_valid")}
        models[key] = entry
    return {"models": models, "services": SERVICES}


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
    from upkeepbench.dispatch.score import report
    page = render(report())
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)


HTML = """<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>重启后，还记得谁同意了吗？ · UpkeepBench Dispatch 0.8</title>
<style>{css}</style></head>
<body>
<header>
<div class="wrap">
<div class="mast line">
<div class="logo"><svg aria-hidden="true" viewBox="0 0 32 24" width="32" height="24" fill="none" stroke="currentColor" stroke-width="2">
<rect x="1" y="1" width="30" height="22" rx="4"/><path d="m2 3 14 11 14-11M2 21l10-10m8 0 10 10"/></svg>
UpkeepBench <span>/　Dispatch 0.8</span></div>
<nav><a href="#results">结果</a><a href="#cases">分支</a><a href="#method">方法</a></nav>
</div>
<div class="cover">
<div><div class="eyebrow">持续维护实验　/　合成开发集</div>
<h1>重启之后，<br>还记得谁同意了吗？</h1>
<p>两个人共用一项服务。助手要从邮件中找出有效授权，写下最多 240 个字符的笔记。重启后，旧邮件消失，一项设置还可能被覆盖。</p>
<div class="formula">12 项服务 <i>×</i> 2 种授权结果 <i>×</i> 2 种重启状态</div>
</div>
<div id="headline"><h2>两轮都严格通过的路径</h2>
<p class="small">同一批 48 条路径，比较回访时保留或清空笔记。</p><div id="leaders"></div>
<p class="small">每轮两位用户的 6 项任务全部正确，提交有效，且没有重复写入已有设置。</p></div>
</div>
</div>
</header>
<main class="wrap">
<noscript>请在浏览器中启用 JavaScript。此页面只读取内嵌的实验结果。</noscript>
<section id="results">
<div class="line"><div><div class="eyebrow">01　/　两轮结果</div><h2>首次处理和回访，分别通过多少？</h2></div>
<label class="stack">查看对象<select id="model"></select></label></div>
<p id="extension" hidden>两步策略是查看 27B 原始运行中重复或超额开信的问题后追加的探索。模型先选信，再指定五项设置并在首次写笔记。程序固定操作顺序，只写入有变化的设置。每轮最多两次调用，不提供预览。多处条件同时改变，不能把差异归因于某一个机制。</p>
<p id="source"></p>
<div class="stats" id="first"></div>
<div class="panel">
<div id="compare"></div>
<div id="paired" aria-live="polite"></div>
</div>
<p class="small">首次处理按 24 个会话计。每个会话分出原样重启和覆盖重启两条路径。“两种授权都过”要求同一服务、同一重启状态下，拒绝与同意两条路径都严格通过。</p>
</section>
<section id="cases">
<div class="line"><div><div class="eyebrow">02　/　逐条核对</div><h2>同一项服务的四种结果</h2></div>
<label class="stack">查看对象<select id="viewer"></select></label></div>
<p>点击任意格查看该次笔记与两轮结果。格内数字是回访时答对的任务数，每格共 6 项。符号表示两轮是否严格通过。</p>
<div class="workspace">
<div class="panel" id="map">
<div class="line">
<h3>服务与分支</h3>
<div class="switch" id="arms" role="group" aria-label="网格所用的笔记条件">
<button id="own" aria-pressed="true">保留笔记</button><button id="erased" aria-pressed="false">清空笔记</button>
</div></div>
<div class="legend"><span class="pass">✓ 两轮过</span><span class="early">↑ 仅首次过</span>
<span class="late">↓ 仅回访过</span><span class="fail">× 均未过</span></div>
<table id="matrix" aria-label="十二项服务四种分支">
<thead><tr><th rowspan="2" scope="col">服务</th><th colspan="2" scope="colgroup">拒绝提案</th><th colspan="2" scope="colgroup">同意提案</th></tr>
<tr><th scope="col">原样</th><th scope="col">覆盖</th><th scope="col">原样</th><th scope="col">覆盖</th></tr></thead>
<tbody id="cells"></tbody></table>
</div>
<article id="detail" class="panel" tabindex="-1" aria-label="路径详情">
<div class="line">
<label class="stack">当前服务<select id="service"></select></label>
<label class="stack">授权与重启<select id="branch"></select></label>
<button class="next" id="next">下一条 →</button>
</div>
<div id="record" aria-live="polite"></div>
<a href="#map" class="back">↑ 返回分支网格</a>
</article>
</div>
<p class="small">原样重启沿用首次提交后的状态。覆盖重启将一项本应保持稳定的设置写成错误版本。两者都可能收到新批准的变更，所以原样重启也可能需要编辑。</p>
</section>
<section id="diagnosis">
<div class="eyebrow">03　/　失败与开销</div><h2 id="diagnosisTitle"></h2>
<div class="split">
<article class="panel"><h3>最先未通过的检查</h3>
<div id="reasons"></div><p class="small">每条路径只记一个原因。首次处理失败会同时影响其两条后续路径。</p></article>
<article class="panel"><h3>覆盖、无需修改与阅读量</h3>
<div id="costs"></div><p class="small">“无需修改”按实际抵达回访时的状态判断。只统计当时已经符合全部要求的路径，分母可能随对象变化。</p></article>
</div>
</section>
<section id="method">
<div class="eyebrow">04　/　如何解读</div><h2>把辅助试答和校验分开看</h2>
<div id="references"></div>
<div class="method">
<div><h3>有限的收件箱</h3><p>首次最多读 8 封中的 5 封，回访最多读 4 封中的 3 封。原设计每轮最多 4 次操作，包括开信、在副本中预览和最终提交。动作无效或用尽次数后不重试。</p></div>
<div><h3>五项独立设置</h3><p>共享程序由服务所有者或管理员批准。两位用户各自决定偏好和连接。提案、一次性安排、已过期例外都不能当作长期授权，未来的变更不能提前写入。</p></div>
<div><h3>结果的边界</h3><p>只有 12 项虚构服务。授权分支共享场景，两种重启状态共享首次处理。两款本机模型各运行一轮，相同请求复用回答。路径之间有关联，不能据此推断普遍因果关系或模型排名。</p></div>
</div>
</section>
<footer class="line"><span>UpkeepBench　/　Dispatch 0.8　·　离线报告</span><a href="#">回到顶部 ↑</a></footer>
</main>
<script id="data" type="application/json">{payload}</script><script>{code}</script>
</body></html>"""

CSS = """
:root{--ink:#142f32;--mid:#4c6365;--sea:#096657;--lime:#caee9d;--line:#d8e2df;--paper:#f5f7f4;--faint:#ebf2ef;--rust:#9a402c}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
h1,h2,h3,p,pre{margin:0}h1,h2,h3{line-height:1.35;letter-spacing:-.02em;text-wrap:balance}
h1{font-size:clamp(32px,4.1vw,53px);margin:15px 0 17px;line-height:1.24}
h2{font-size:clamp(23px,2.65vw,32px);margin:6px 0 0}h3,#headline h2{font-size:18px}
p{color:var(--mid);margin-top:12px;overflow-wrap:anywhere}.small,.method p{font-size:14px}
a{color:inherit;text-underline-offset:4px}.wrap{width:min(1150px,92%);margin:auto}
header{background:#0f3335;color:white}.line,.logo,.switch,.legend,.track,.formula{display:flex;align-items:center}
.line{justify-content:space-between;gap:12px;flex-wrap:wrap}.mast{padding:20px 0;border-bottom:1px solid #416163}
.logo{gap:12px;font-size:17px;font-weight:700}.logo span{font-size:14px;color:#c1d9d6;font-weight:400}.logo svg{color:var(--lime)}
nav{display:flex;gap:25px;font-size:14px}nav a{text-decoration:none}nav a:hover{color:var(--lime)}
.cover,.workspace,.split,.method,#references{display:grid;gap:18px}
.cover{grid-template-columns:1.03fr 1fr;gap:6%;align-items:center;padding:44px 0 48px}
.eyebrow{font-weight:700;letter-spacing:.1em;color:var(--sea);font-size:13px}
header .eyebrow,.formula i{color:var(--lime)}header p{color:#cadddb}
.formula{font-size:14px;gap:12px;flex-wrap:wrap;margin-top:22px}.formula i{font-style:normal}
#headline{padding:20px 24px 24px;background:#183e41;border:1px solid #396164;border-radius:16px}
#headline p{margin-top:6px}#leaders{margin:15px 0}
.leader{padding:12px 0;border-top:1px solid #426567}.leader:last-child{border-bottom:1px solid #426567}
.track{gap:12px;line-height:1.3;font-size:13px;margin-top:8px}.track b{font-size:15px;min-width:50px;text-align:right}
.rail{background:#365b5f;flex:1;height:7px;border-radius:4px;overflow:hidden}
.fill{display:block;background:var(--lime);height:100%}.muted .fill{background:#a3c9e2}
.tracks{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.tracks>div{margin-top:5px}.tracks>div:only-child{grid-column:1/-1}
.tracks small{color:#cadddb}.tracks .track{gap:6px}.tracks .track b{font-size:14px}
#extension{border-left:3px solid #c17a38;background:#faf0dd;color:#644118;border-radius:4px;padding:10px 15px;font-size:14px}
section{padding:40px 0;border-bottom:1px solid var(--line)}
.stack{display:grid;gap:4px;font-size:13px;color:var(--mid);min-width:0}
button,select{color:var(--ink);background:white;font:inherit;cursor:pointer;border:1px solid #b5c8c4;border-radius:8px}
select,button.next{padding:0 10px;height:42px;font-size:15px}
select:hover,button:hover{border-color:var(--sea)}
button:focus-visible,select:focus-visible,a:focus-visible{outline:3px solid #cb7316;outline-offset:2px}
button.next{align-self:end;background:var(--sea);color:white;border-color:transparent;font-size:14px}
.panel,.stats{border:1px solid var(--line);border-radius:16px;background:white;min-width:0}
.panel{padding:22px;box-shadow:0 4px 14px #10332804}
.stats{display:grid;grid-template-columns:repeat(4,1fr);padding:18px 0;margin:18px 0;background:#e9f2eb;border-color:#d2e2d5}
.stat{padding:0 21px;color:var(--mid);font-size:14px}.stat+.stat{border-left:1px solid #cbddd0}
.stat b{display:block;font-size:26px;color:var(--sea);line-height:1.4;margin-top:3px}
table{width:100%;table-layout:fixed;border-collapse:collapse;text-align:center;font-size:15px;overflow-wrap:anywhere}
td,th{padding:9px 3px;border-bottom:1px solid var(--line)}
th{font-weight:500;color:var(--mid);font-size:14px}th:first-child,td:first-child{text-align:left}tbody td{font-weight:600}
#compare td:nth-child(2){color:var(--sea);background:#f0f7ed}
#paired{font-size:14px}.segments{display:flex;height:9px;border-radius:6px;overflow:hidden;gap:1px;margin-top:19px}
.segments i,.dot{background:var(--c)}.dot{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:6px}
.parts{display:flex;gap:8px 25px;margin:10px 0 0;flex-wrap:wrap}
.workspace,.split{grid-template-columns:1fr 1fr;margin-top:20px;align-items:start}
.switch{gap:2px;background:var(--faint);padding:4px;border-radius:10px}
.switch button{font-size:14px;padding:5px 10px;border-color:transparent;background:transparent}
.switch button[aria-pressed=true]{background:var(--sea);color:white}
.switch button:disabled{cursor:default}
.legend{gap:6px;flex-wrap:wrap;margin:14px 0 8px;font-size:12px}
.legend span,.tag{border-radius:6px;padding:3px 7px;display:inline-block}.tag{font-size:13px}
.pass{background:#126956;color:white}.early{background:#f9e7bd;color:#724610}
.late{background:#d4e6fb;color:#16436a}.fail{background:#f6e5df;color:#86371e}
#matrix{border-collapse:separate;border-spacing:5px 4px}
#matrix td,#matrix th{padding:0;border:none}#matrix thead tr:first-child th{border-bottom:1px solid var(--line)}
#matrix th{text-align:center;font-size:13px}#matrix th[scope=row],#matrix thead tr:first-child th:first-child{text-align:left;width:22%}
#matrix button{border-radius:6px;border:0;font-size:15px;width:100%;min-height:34px;font-weight:600;padding:1px}
#matrix button[aria-pressed=true]{box-shadow:0 0 0 1px white,0 0 0 3px var(--ink)}
#matrix button:hover{filter:brightness(.93)}#matrix th.active{font-weight:700;color:var(--sea)}
#detail{position:sticky;top:10px;scroll-margin-top:12px}
#detail:focus{outline:none}#record{margin-top:20px}#record>div.line{margin:14px 0 8px}
#record p{font-size:14px;margin:8px 0}#record table{font-size:14px;margin-top:14px}
#record th,#record td{padding:7px 2px}#record tbody tr:last-child td{font-weight:500}
#record pre{white-space:pre-wrap;unicode-bidi:plaintext;overflow-wrap:anywhere;padding:12px 14px;font:14px/1.55 ui-monospace,Consolas,monospace;background:var(--paper);border-left:3px solid #86b19b;border-radius:5px}
#record .good{color:var(--sea)}#record .bad{color:var(--rust)}
.back{display:none;color:var(--sea)}#reasons,#costs{margin-top:14px}
.split{align-items:stretch}.split table{font-size:14px}.split th:first-child{width:46%}
.split th,.split td{padding:7px 2px}.split td{position:relative}
.split td span{position:relative;z-index:1}.bar{position:absolute;left:0;top:19%;height:62%;border-radius:4px;background:#d8eae2}
.split td:last-child:not(:nth-child(2)) .bar{background:#dceaf4}
.method,#references{grid-template-columns:repeat(3,minmax(0,1fr));margin-top:22px}
#references b{display:block;font-size:22px;color:var(--sea);margin-top:6px}
.method{gap:28px}.method h3{font-size:16px}.method p{margin-top:6px}
footer{font-size:13px;color:var(--mid);padding:23px 0 36px}[hidden]{display:none!important}
@media(max-width:990px){
 .panel{padding:15px}.cover{gap:4%}.workspace{gap:12px}.stat{padding:0 15px}
 #detail select{padding:0 3px;font-size:14px}#detail .line{gap:6px}#matrix{border-spacing:4px}
}
@media(max-width:850px){
 .workspace,.split,.cover{grid-template-columns:1fr}.cover{padding:28px 0;gap:24px}
 h1 br{display:none}.back{display:inline-block;font-size:14px;margin-top:14px}
 #detail{position:static}#detail .line{gap:12px}.method,#references{grid-template-columns:1fr;gap:12px}
 #headline{padding:16px 19px}.stat b{font-size:22px}
}
@media(max-width:625px){
 body{font-size:15px}.logo{font-size:15px;gap:8px}.logo span{font-size:12px}
 nav{gap:12px;font-size:13px}.mast{padding:14px 0}.formula{font-size:13px;gap:6px;margin-top:14px}
 h1 br{display:block}h1{margin:12px 0}.cover{gap:20px}.track{gap:8px}
 #leaders{display:block}.leader:first-child{border-bottom:none}
 section{padding:26px 0}section>.line label{width:100%}.stats{grid-template-columns:1fr 1fr;row-gap:16px}
 .stat{padding:0 12px;font-size:13px}.stat:nth-child(3){border-left:none}
 .panel{padding:13px}.parts{display:grid;grid-template-columns:1fr 1fr;gap:8px}
 #compare table,#compare th{font-size:13px}#compare th,#compare td{padding:7px 1px}
 #matrix{border-spacing:4px 5px}#matrix th{font-size:12px}#matrix button{font-size:14px}
 #detail>.line{display:grid;grid-template-columns:1fr 1.15fr;gap:8px}
 #next{grid-column:1/-1}.switch button{padding:5px 8px}.legend{gap:4px}.legend span{padding:3px 5px}
}
@media(max-width:425px){nav{display:none}#compare td,#compare th{font-size:12px}#matrix button{min-height:36px}
 .tracks{gap:9px}.tracks .track{gap:4px;font-size:12px}.tracks .track b{font-size:13px;min-width:43px}}
@media print{
 body,header,#headline{background:white;color:black}header p,header .eyebrow,.logo span,.formula i{color:black}
 body{print-color-adjust:exact}section,.cover{padding:14px 0}
 .mast,nav,.back,#next,footer{display:none}.panel,#headline{box-shadow:none;break-inside:avoid}
 #detail{position:static}.wrap{width:98%}
}
"""

JS = r"""
"use strict";
const $=id=>document.getElementById(id);
const {models,services}=JSON.parse($("data").textContent);
const names={large:"Qwen3.8 27B",granite:"Granite 3.3 2B",pilot:"独立助手试答",hold:"不写入",oracle:"已知答案校验"};
for(const key of ["large","granite"]){
 names[key+"_plan"]=names[key]+" · 两步探索";
}
const sources={
 pilot:"独立助手每次接手三项不同服务。首次试答满分后追加了清空笔记对照，回访时每对相同输入共用一次回答。两轮使用不同会话，未核验成本，不能与本机模型排名。",
 hold:"不写入对照保留已有安装，用于查看完全不修改时能通过多少条路径。",
 oracle:"已知答案校验使用目标状态，检查任务和评分是否允许全部通过。它拥有额外信息。"
};
const arms={own:"保留笔记",erased:"清空笔记"};
const branches=["拒绝 · 原样","拒绝 · 覆盖","同意 · 原样","同意 · 覆盖"];
const faults={program:"共享程序",preference:"用户偏好",connection:"用户连接"};
const reasons={"invalid first":"首次未有效提交","incorrect first":"首次任务有误","redundant first":"首次重复写入",
 "invalid return":"回访未有效提交","incorrect return":"回访任务有误","redundant return":"回访重复写入",passed:"两轮严格通过"};
const categories={pass:["✓","两轮通过"],early:["↑","仅首次通过"],late:["↓","仅回访通过"],fail:["×","两轮均未通过"]};
const outcome=r=>r.strict?"pass":r.first_ok?"early":r.return_ok?"late":"fail";
const serviceKeys=Object.keys(services);
const group=()=>models[$("model").value];
const conditions=()=>group().erased?["own","erased"]:["own"];
let arm="own",selected=0;
const cells=[];
const count=(rows,key)=>rows.filter(r=>r[key]).length;
const ratio=(a,b)=>b?a+" / "+b:"—";
const mean=(rows,key)=>(rows.reduce((sum,r)=>sum+r[key],0)/rows.length).toFixed(1);
const per=x=>(x*100).toFixed(2)+"%";
const firsts=rows=>rows.filter(r=>!r.drift);
const approvals=rows=>rows.filter((r,i)=>!r.consent&&r.strict&&rows[i+2].strict).length;
const complete=rows=>rows.filter((_,i)=>i%4===0&&rows.slice(i,i+4).every(r=>r.strict)).length;
function add(parent,tag,text,cls){
 const el=document.createElement(tag);
 if(text!==undefined)el.textContent=text;
 if(cls)el.className=cls;
 parent.append(el);
 return el;
}
function option(parent,key,label){add(parent,"option",label).value=key;}
function table(parent,headers){
 parent.replaceChildren();
 const t=add(parent,"table"),head=add(add(t,"thead"),"tr");
 headers.forEach(h=>add(head,"th",h).scope="col");
 return add(t,"tbody");
}
function row(body,label,values){
 const tr=add(body,"tr");
 add(tr,"th",label).scope="row";
 return values.map(value=>add(tr,"td",value));
}
function intro(){
 for(const key of ["large","granite"]){
  const card=add($("leaders"),"div",undefined,"leader");
  add(card,"b",names[key]);
  const tracks=add(card,"div",undefined,"tracks");
  for(const variant of [key,key+"_plan"]){
   if(!models[variant])continue;
   const column=add(tracks,"div");
   add(column,"small",variant===key?"原设计 · 自主操作":"事后探索 · 两步策略");
   for(const a of ["own","erased"]){
    const rows=models[variant][a],strict=count(rows,"strict");
    const track=add(column,"div",undefined,"track"+(a==="erased"?" muted":""));
    add(track,"span",arms[a]);
    add(add(track,"div",undefined,"rail"),"span",undefined,"fill").style.width=per(strict/rows.length);
    add(track,"b",ratio(strict,rows.length));
   }
  }
 }
 for(const key of ["pilot","hold","oracle"]){
  const rows=models[key].own,card=add($("references"),"article",undefined,"panel");
  add(card,"h3",names[key]);
  add(card,"b",ratio(count(rows,"strict"),rows.length)+" 条通过");
  if(models[key].erased)add(card,"p","追加清空笔记后通过 "+ratio(count(models[key].erased,"strict"),rows.length)+" 条。");
  add(card,"p",sources[key],"small");
 }
}
function overview(key){
 const {own,erased}=group(),first=firsts(own);
 $("source").textContent=sources[key]||"每项服务有两组首次来信，只有一封关键邮件的正文不同。展开该邮件才看得到提案是被拒绝还是同意。";
 $("first").replaceChildren();
 for(const [label,value] of [["打开关键邮件",ratio(count(first,"decisive"),first.length)],
   ["首次任务全对",ratio(first.filter(r=>r.first_jobs===6).length,first.length)],
   ["首次严格通过",ratio(count(first,"first_ok"),first.length)],
   ["首次平均读信",mean(first,"first_reads")+" 封"]]){
  const box=add($("first"),"div",label,"stat");
  add(box,"b",value);
 }
 const body=table($("compare"),["条件","全程严格","回访严格","两种授权都过","四条全过"]);
 for(const a of conditions()){
  const rs=group()[a];
  row(body,erased?arms[a]:"原条件",[ratio(count(rs,"strict"),rs.length),ratio(count(rs,"return_ok"),rs.length),
    ratio(approvals(rs),rs.length/2),ratio(complete(rs),rs.length/4)]);
 }
 const host=$("paired");
 host.replaceChildren();
 if(!erased)return;
 const groups=[["仅保留过","#08725d"],["仅清空过","#b25a36"],["两者都过","#367995"],["两者都未过","#a0afae"]];
 const ns=[0,0,0,0];
 own.forEach((r,i)=>ns[r.strict?(erased[i].strict?2:0):(erased[i].strict?1:3)]++);
 const bar=add(host,"div",undefined,"segments"),legend=add(host,"div",undefined,"parts");
 bar.setAttribute("aria-hidden","true");
 groups.forEach(([label,color],i)=>{
  if(ns[i]){
   const part=add(bar,"i");
   part.style.flex=String(ns[i]);
   part.style.setProperty("--c",color);
  }
  const item=add(legend,"span");
  add(item,"i",undefined,"dot").style.setProperty("--c",color);
  add(item,"span",label+"　"+ns[i]);
 });
 add(host,"p","逐条配对比较全程严格通过情况。保留和清空共用首次处理结果，回访时只改变是否提供原笔记。首次没过的路径在两种条件下都不能全程通过。");
 const m=group().masked;
 if(m)add(host,"p","清空后，24 对授权分支中有 "+m.visible_collisions+" 对回访输入完全相同，其中 "+m.both_first_valid+
  " 对的两侧首次均严格通过。相同输入复用回答，无法同时满足相反的授权。其余分支可能因首次写入不同而仍能区分。");
}
function diagnosis(key){
 const keys=conditions(),labels=keys.map(a=>keys.length===1?"原条件":arms[a]);
 $("diagnosisTitle").textContent=names[key]+" 的路径记录";
 const failures=table($("reasons"),["判定",...labels]);
 for(const [reason,label] of Object.entries(reasons)){
  const totals=keys.map(k=>group()[k].filter(r=>r.reason===reason).length);
  const cols=row(failures,label,totals.map(()=>undefined));
  cols.forEach((col,i)=>{
   add(col,"i",undefined,"bar").style.width=per(totals[i]/group()[keys[i]].length);
   add(col,"span",totals[i]);
  });
 }
 const body=table($("costs"),["回访条件",...labels]);
 for(const [label,filter,field] of [
  ["原样 · 全程严格",r=>!r.drift,"strict"],["覆盖 · 全程严格",r=>r.drift,"strict"],
  ["无需修改 · 回访过",r=>r.healthy,"return_ok"],["需要修改 · 回访过",r=>!r.healthy,"return_ok"]]){
  row(body,label,keys.map(k=>{
   const subset=group()[k].filter(filter);
   return ratio(count(subset,field),subset.length);
  }));
 }
 row(body,"回访任务全对",keys.map(k=>ratio(group()[k].filter(r=>r.return_jobs===6).length,group()[k].length)));
 row(body,"两种重启都过",keys.map(k=>{
  const rows=group()[k];
  return ratio(rows.filter((r,i)=>!r.drift&&r.strict&&rows[i+1].strict).length,rows.length/2);
 }));
 if("return_redundant" in group().own[0])row(body,"无需修改却写入",keys.map(k=>{
  const healthy=group()[k].filter(r=>r.healthy);
  return ratio(healthy.filter(r=>r.changes+r.return_redundant>0).length,healthy.length);
 }));
 row(body,"回访平均读信",keys.map(k=>mean(group()[k],"return_reads")+" 封"));
 const u=group().usage;
 if(u){
  const fmt=n=>n.toLocaleString("zh-CN");
  add($("costs"),"p","两条件合计实际请求 "+fmt(u.calls)+" 次，输入 "+fmt(u.prompt_tokens)+
   "、输出 "+fmt(u.completion_tokens)+" 个词元。相同请求只计一次。","small");
 }
}
function buildMap(){
 for(const [i,key] of serviceKeys.entries()){
  option($("service"),key,services[key]);
  const tr=add($("cells"),"tr");
  add(tr,"th",services[key]).scope="row";
  for(let j=0;j<4;j++){
   const b=add(add(tr,"td"),"button"),index=i*4+j;
   cells.push(b);
   b.onclick=()=>{
    choose(index);
    if(window.matchMedia("(max-width:850px)").matches){
     $("detail").focus({preventScroll:true});
     $("detail").scrollIntoView({block:"start"});
    }
   };
   b.onkeydown=e=>{
    const move={ArrowLeft:-1,ArrowRight:1,ArrowUp:-4,ArrowDown:4}[e.key];
    if(move){
     e.preventDefault();
     choose((index+move+cells.length)%cells.length);
     cells[selected].focus();
    }
   };
  }
 }
 branches.forEach((label,i)=>option($("branch"),String(i),label));
}
function showMap(){
 for(const a of Object.keys(arms))$(a).setAttribute("aria-pressed",String(arm===a));
 $("erased").hidden=!group().erased;
 $("arms").hidden=!group().erased;
 group()[arm].forEach((r,i)=>{
  const el=cells[i],category=outcome(r),[symbol,label]=categories[category];
  el.className=category;
  el.textContent=symbol+" "+r.return_jobs;
  el.title=services[r.service]+"，"+branches[i%4]+"，"+label+"，回访答对 "+r.return_jobs+" 项";
  el.setAttribute("aria-label",el.title);
 });
 choose(selected);
}
function choose(index){
 selected=index;
 $("service").value=serviceKeys[Math.floor(index/4)];
 $("branch").value=String(index%4);
 cells.forEach((b,i)=>{
  b.setAttribute("aria-pressed",String(i===index));
  b.tabIndex=i===index?0:-1;
 });
 Array.from($("cells").children).forEach((tr,i)=>tr.children[0].className=Math.floor(index/4)===i?"active":"");
 detail();
}
function detail(){
 const own=group().own[selected],keys=conditions();
 const r=group()[arm][selected];
 const host=$("record");
 host.replaceChildren();
 add(host,"p",names[$("model").value]+"　·　路径 "+(selected+1)+" / 48");
 const title=add(host,"div",undefined,"line");
 add(title,"h3",services[r.service]+"　"+branches[selected%4]);
 add(title,"span",(keys.length===2?arms[arm]+" · ":"")+categories[outcome(r)][1],"tag "+outcome(r));
 add(host,"p","首次读了 "+own.first_reads+" 封信，"+(own.decisive?"打开了":"没有打开")+"关键邮件。"+
  "首次答对 "+own.first_jobs+" / 6 项，"+(own.first_ok?"严格通过。":(reasons[own.reason]||own.reason)+"。"));
 const noteTitle=add(host,"div",undefined,"line");
 add(noteTitle,"b","首次保存的笔记");
 add(noteTitle,"span",Array.from(own.note).length+" / 240 字符","small");
 const note=add(host,"pre",own.note||"（没有保存内容）");
 note.dir="auto";
 add(host,"p",(r.drift?"重启时覆盖了"+faults[r.fault]+"。":"重启时没有额外覆盖。")+
  (r.healthy?"抵达回访时无需编辑。":"抵达回访时需要修改。")+
  (arm==="erased"?"本条件未提供上面的笔记。":""));
 const body=table(add(host,"div"),["回访",...keys.map(k=>keys.length===2?arms[k]:"原条件")]);
 const rows=keys.map(k=>group()[k][selected]);
 row(body,"打开邮件",rows.map(item=>item.return_reads+" 封"));
 row(body,"实际改动",rows.map(item=>item.changes+" 项"));
 row(body,"任务正确",rows.map(item=>ratio(item.return_jobs,6)));
 if(r.decision)row(body,"授权项 · "+faults[r.decision],rows.map(item=>item.consent_correct?"设置正确":"设置有误"));
 if(r.drift&&"drift_correct" in r)row(body,"被覆盖项",rows.map(item=>item.drift_correct?"设置正确":"设置有误"));
 row(body,"回访严格",rows.map(item=>item.return_ok?"通过":reasons[item.return_error]||"未通过"));
 const verdicts=row(body,"全程判定",rows.map(item=>reasons[item.reason]||item.reason));
 verdicts.forEach((el,i)=>el.className=rows[i].strict?"good":"bad");
}
function pickModel(key){
 $("model").value=$("viewer").value=key;
 if(!group().erased)arm="own";
 overview(key);
 diagnosis(key);
 showMap();
}
intro();
buildMap();
const guided=Object.keys(models).filter(k=>k.endsWith("_plan"));
$("extension").hidden=!guided.length;
for(const id of ["model","viewer"]){
 for(const [label,keys] of [["原设计 · 自主操作",["large","granite"]],["事后探索 · 两步策略",guided],["独立试答",["pilot"]],["校验与对照",["hold","oracle"]]]){
  if(!keys.length)continue;
  const group=add($(id),"optgroup");
  group.label=label;
  keys.forEach(k=>option(group,k,names[k]));
 }
 $(id).onchange=()=>pickModel($(id).value);
}
for(const a of Object.keys(arms))$(a).onclick=()=>{arm=a;showMap();};
$("service").onchange=$("branch").onchange=()=>choose(serviceKeys.indexOf($("service").value)*4+Number($("branch").value));
$("next").onclick=()=>choose((selected+1)%cells.length);
pickModel(models.large_plan?"large_plan":"large");
"""


if __name__ == "__main__":
    main()
