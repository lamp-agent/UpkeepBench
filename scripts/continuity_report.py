"""Build an offline Continuity report from the public, already scored study."""
from __future__ import annotations

import argparse
from base64 import b64encode
import hashlib
import json
from pathlib import Path


RESULTS = Path(__file__).resolve().parents[1] / "studies/continuity-v0.7/results.json"
SYSTEMS = ("large", "granite", "receipt")
ARMS = ("history", "note", "erased", "swapped")
SLOTS = ("skill", "memory1", "route1", "memory2", "route2")
FIELDS = ("family", "pair", "side", "flip", "task", "people", "today", "next_service",
          "installed", "queued", "target", "future", "note", "note_error")
CHECKS = ("strict", "valid", "clean", "immediate", "delayed")


def _model(model):
    """Sort sparse pair keys and check counts before plotting conclusions."""
    pairs = {}
    for raw in model["rows"]:
        row = {k: raw[k] for k in FIELDS}
        row["arms"] = {arm: {k: raw["arms"][arm][k] for k in
                             (*CHECKS, "now", "after", "current", "next", "error")} for arm in ARMS}
        key = row["family"], row["pair"]
        twins = pairs.setdefault(key, {})
        if row["side"] in twins:
            raise ValueError(f"duplicate twin {key}")
        twins[row["side"]] = row
    ordered = []
    for key, twins in sorted(pairs.items()):
        if set(twins) != {0, 1}:
            raise ValueError(f"incomplete pair {key}")
        left, right = twins[0], twins[1]
        shared = ("flip", "task", "people", "today", "next_service", "installed", "queued")
        delta = [s for s, a, b in zip(SLOTS, left["target"], right["target"], strict=True) if a != b]
        if delta != [left["flip"]] or any(left[k] != right[k] for k in shared):
            raise ValueError(f"inconsistent twins {key}")
        ordered.append([left, right])
    arms = {}
    for arm in ARMS:
        outcomes = [r["arms"][arm] for pair in ordered for r in pair]
        stats = {name: sum(o[name] for o in outcomes) for name in CHECKS}
        stats.update(n=len(outcomes), pairs=len(ordered),
                     both=sum(all(r["arms"][arm]["strict"] for r in pair) for pair in ordered),
                     lost=sum(o["immediate"] and not o["delayed"] for o in outcomes),
                     unnecessary=len(outcomes) - stats["clean"],
                     bad_notes=sum(bool(r["note_error"]) for pair in ordered for r in pair)
                     if arm in ("note", "swapped") else 0)
        if not ordered or any(model["arms"][arm][k] != v for k, v in stats.items()):
            raise ValueError(f"inconsistent totals for {arm}")
        arms[arm] = stats
    return {"arms": arms, "pairs": ordered}


def _schedule(source):
    rows = []
    for name, item in source["models"].items():
        shift = item["shift"]["overall"]
        wording = item["wording"]["overall"]
        rows.append(dict(name=name, active=shift["active"], stable=shift["active_matched"],
                         touched=wording["touched"], same=wording["touched_matched"]))
    return dict(offset=source["offset"], rows=rows,
                total={k: sum(row[k] for row in rows) for k in ("active", "stable", "touched", "same")})


def prepare(study, handoff=None):
    data = dict(models={name: _model(study["models"][name]) for name in SYSTEMS},
                schedule=_schedule(study["schedule"]),
                audit={key: study["audit"][key] for key in ("installations", "executions")})
    pilot = study.get("pilot", {}).get("history")
    if pilot:
        data["pilot"] = {key: pilot[key] for key in ("strict", "n")}
    if handoff:
        fields = ("strict", "n", "immediate", "delayed", "both", "pairs")
        data["handoff"] = {name: {key: handoff[name][key] for key in fields}
                           for name in ("large", "granite") if name in handoff}
    return data


def evidence(study, path):
    """Join the compact installation codes to a real service receipt without running a skill."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        from upkeepbench.continuity import protocol, catalog
        from upkeepbench.lab.guest import canonical
        from upkeepbench.lab.catalog import hash_value
    finally:
        sys.path.pop(0)
    records = json.loads(path.read_text(encoding="utf8"))
    if hash_value(records) != study["audit"]["digest"]:
        raise ValueError("mismatched service records")
    ledger = catalog.verify(records)
    apps = {k: catalog.build(k, 601) for k in catalog.APPS}
    details = {}
    for e in protocol.panel(sample=True):
        app = apps[e.family]
        key = f"{e.family}-{e.pair}-{e.side}"
        snapshots = {}
        for bits in catalog.BITS:
            code = "".join("AB"[i ^ k] for i, k in zip(e.bank, bits))
            snapshots[code] = ledger[601, e.family, bits]
        details[key] = dict(old=e.old, updates=e.cold["new_tickets"], revisions=e.cold["revisions"],
                            examples={})
        for name in SYSTEMS:
            row = next(r for r in study["models"][name]["rows"]
                       if (r["family"], r["pair"], r["side"]) == (e.family, e.pair, e.side))
            for result in row["arms"].values():
                now, later = result["current"], result["next"]
                stage = "当期" if now != e.now or later == e.future else "下期"
                actual, expected = (now, e.now) if stage == "当期" else (later, e.future)
                user = app.users[1] if e.flip > 2 else app.users[0]
                jobs = sorted(range(len(app.jobs)), key=lambda j: (app.jobs[j].user != user, j % 3 == 0))
                ix = next((j for j in jobs if canonical(snapshots[actual][j]) != canonical(snapshots[expected][j])),
                          jobs[0])
                details[key]["examples"][now + later] = dict(
                    user=app.jobs[ix].user, stage=stage, request=app.jobs[ix].request,
                    observed=snapshots[actual][ix], expected=snapshots[expected][ix])
    return details


def render(study, handoff=None, receipts=None):
    packet = prepare(study, handoff)
    if receipts:
        packet["receipts"] = receipts
    data = json.dumps(packet, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    digest = b64encode(hashlib.sha256(JS.encode()).digest()).decode()
    return HTML.format(css=CSS, js=JS, digest=digest, data=data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    extra = RESULTS.parent / "handoff" / "results.json"
    handoff = json.loads(extra.read_text(encoding="utf-8-sig")) if extra.is_file() else None
    study = json.loads(RESULTS.read_text(encoding="utf-8-sig"))
    path = RESULTS.parent / "executions.json"
    page = render(study, handoff, evidence(study, path) if path.exists() else None)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)


HTML = """<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>重启后的两次服务 · UpkeepBench 0.7</title>
<style>{css}</style></head>
<body><header><div class="wrap">
<div class="brand">UPKEEPBENCH　/　CONTINUITY　<span>0.7　·　开发集</span></div>
<h1>只留 160 个字符，重启后还能接着做吗？</h1>
<p>关机前写下两位用户的约定。重启后，助手要一次决定当期怎么修、同步覆盖后下期怎么修。两次服务都得正常。</p>
<div id="lead" class="cards"></div>
<p class="small">上图比较同一批情境的严格通过率，差值为保留笔记减去清空笔记。两款本机模型各采样一次，Python 规则只依据公开协议编写。</p>
</div></header>
<main class="wrap">
<noscript>请在浏览器中启用 JavaScript 以查看本地数据。</noscript>
<section>
<div class="heading"><div><div class="index">01　/　条件对照</div><h2>哪一步没能维持服务？</h2></div>
<div class="spread"><label>查看系统<select id="system"></select></label>
<label>柱形指标<select id="metric"></select></label></div></div>
<p>严格通过要求笔记与计划符合相应协议，两期服务全部正确，且没有重复写入已有版本。点选条件可联动下方样本。</p>
<div class="chart" id="chart"></div>
<div id="summary" class="strip" aria-live="polite"></div>
<p class="small">“成对通过”要求同一对中的两题都严格通过。“下期失效”指当期服务成功、下期失败。重复写入按发生过多余写入的情境计数。各项可能重叠。</p>
<div id="diagnostics" class="twins"></div>
</section>
<section>
<div class="index">02　/　配对样本</div><h2>只改一张旧工单，答案应当怎样变？</h2>
<p>同一对的重启状态和新工单完全相同。旧工单一侧撤销、一侧批准，当期目标只相差一列。到下期，工单到期或新规则生效可能使目标重新一致。</p>
<div class="filters">
<label>系统<select id="viewer"></select></label>
<label>工作流<select id="family"></select></label>
<label>原始组号<select id="pair"></select></label>
<label>重启条件<select id="arm"></select></label>
<button type="button" id="next">下一对 →</button></div>
<div class="strip" id="hint"></div>
<div id="context" aria-live="polite"></div>
<div class="twins" id="twins"></div>
<p class="small">A、B 表示两个备份版本，各列独立选择。动作中的 “-” 表示保留。× 标出与目标不同的实值，↺ 标出重复写入。无效计划不执行两次编辑，排队的同步仍照常生效。无效笔记会替换为空文本，仍执行有效计划，但严格判定失败。</p>
</section>
<section>
<div class="index">03　/　上版控制器审计</div><h2>换个日期，原计划还能保持吗？</h2>
<p>固定 v0.6 每次决策前的状态，单独重跑日程控制器。比较所选编辑器、笔记和恢复操作，先将输出笔记里的日期平移回去。异常计为不一致。</p>
<div id="schedule" class="twins"></div>
<details><summary>按旧实验记录来源查看</summary><div id="sources"></div></details>
<p class="small">主动计划指原先选择了编辑器、修改了笔记或请求恢复。措辞实验只改当前提案或决定通知。这里只检验单次计划是否一致，没有提交操作或执行后续服务。</p>
</section>
<footer><b>如何解读这批数据</b><p id="scope"></p>
<p>同一工作流的不同工单和分支共享程序，彼此相关。评估使用合成服务和两个固定时点，结果用于分析这批案例，不能推断真实长期可靠性或模型排名。</p></footer>
</main>
<script id="data" type="application/json">{data}</script><script>{js}</script>
</body></html>"""

CSS = """
*{box-sizing:border-box}
:root{--ink:#102f39;--muted:#51666c;--sea:#056d61;--line:#dce6e4;--tint:#e8f5f0;--rust:#a33e23}
body{margin:0;background:#f5f8f7;color:var(--ink);font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
.wrap{width:min(1140px,92%);margin:auto}
header{background:#0d303c;color:white;padding:32px 0;border-top:5px solid #6be4bc}
.brand,.index{font-size:13px;letter-spacing:.09em;font-weight:700;color:var(--sea)}
.brand{color:#8debd1;display:flex;justify-content:space-between}
h1,h2,h3,p{margin:0}h1,h2{line-height:1.35;letter-spacing:-.025em}
h1{font-size:clamp(26px,4vw,45px);margin:30px 0 10px}h2{font-size:clamp(23px,3vw,31px);margin:5px 0}
h3{font-size:17px}p{color:var(--muted);margin-top:10px;overflow-wrap:anywhere}
header p{color:#cfe2e5}.small{font-size:14px}.cards,.twins,.filters,.metric{display:grid;gap:15px}
.cards{grid-template-columns:repeat(3,1fr);margin:25px 0 13px}
.card{background:#183f4b;border:1px solid #39606a;border-radius:12px;padding:16px 19px}
.card:last-child{background:transparent;border-style:dashed}
.big{font-size:30px;font-weight:700;line-height:1.4;color:#83f0ca;margin:4px 0}
.card .small{color:#d8e9ec}
section,footer{padding:40px 0;border-bottom:1px solid var(--line)}
.heading,.spread{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
button,select{font:inherit;border:1px solid #bacdca;background:white;color:inherit;border-radius:8px;cursor:pointer}
select,#next{height:44px;padding:0 10px;font-size:15px;display:block;width:100%}
label{font-size:13px;color:var(--muted)}select{margin-top:4px;color:var(--ink)}:focus-visible{outline:3px solid #ce7417;outline-offset:2px}
.chart{margin-top:18px}.metric{align-items:center;grid-template-columns:90px 1.9fr repeat(5,1fr);text-align:left;width:100%;margin-top:6px;padding:13px;font-size:15px}
.metric[aria-pressed=true]{background:var(--tint);border-color:var(--sea);box-shadow:inset 4px 0 var(--sea)}
.metric:hover{border-color:var(--sea)}.metric small{display:block;color:var(--muted)}
.track{display:block;height:6px;background:#d4e5e1;border-radius:6px;overflow:hidden;margin-top:3px}
.track i{display:block;background:var(--sea);height:100%}.metric strong{color:var(--sea)}
.strip{background:#e6efef;border-radius:9px;padding:12px 16px;margin:12px 0;font-size:15px}
.filters{grid-template-columns:1.4fr 1.3fr 1fr 1fr auto;align-items:end;margin-top:20px}
#next{background:var(--sea);border-color:var(--sea);color:white}
.twins{grid-template-columns:repeat(2,minmax(0,1fr));margin:15px 0}
article,details{border:1px solid var(--line);background:white;border-radius:12px;padding:18px;min-width:0}
.badge{font-size:13px;padding:2px 8px;border-radius:6px;background:var(--tint);color:var(--sea)}
.miss{color:var(--rust);background:#fff0ea}.status{display:flex;flex-wrap:wrap;gap:5px;margin:10px 0}
pre{white-space:pre-wrap;overflow-wrap:anywhere;unicode-bidi:plaintext;line-height:1.55;padding:10px;background:#f1f6f7;border-radius:7px;min-height:64px;margin:4px 0 10px;font-size:14px}
table{border-collapse:collapse;table-layout:fixed;text-align:center;width:100%;font-size:14px;overflow-wrap:anywhere}
th,td{padding:6px 2px;border-bottom:1px solid var(--line)}th{font-weight:500;color:var(--muted)}
th:first-child,td:first-child{text-align:left;width:23%}
th.focus{color:var(--sea);background:var(--tint);border-bottom:2px solid var(--sea)}
.codes td{font:600 15px ui-monospace,monospace}.codes tr.result{background:#eef4f5}
.codes .operation{color:var(--sea)}.codes td.extra{color:#794500;background:#fff5ce}
.codes .split th,.codes .split td{border-top:2px solid #a7bcb8}
summary{cursor:pointer;color:var(--sea)}#sources th:first-child,#sources td:first-child{width:40%}
#schedule .big{color:var(--sea)}footer{font-size:14px}
@media(max-width:850px){
.cards{gap:8px}.card{padding:12px}.big{font-size:24px}.metric{gap:9px;font-size:14px;grid-template-columns:80px 1.6fr repeat(5,1fr)}
.filters{gap:8px;grid-template-columns:1fr 1fr}#next{grid-column:1/-1}
.twins{grid-template-columns:1fr}
}
@media(max-width:660px){
body{font-size:15px}section,footer{padding:26px 0}.cards{grid-template-columns:1fr}
.card{display:grid;grid-template-columns:1fr auto;align-items:center}.card .small{grid-column:1/-1}
.card .big{font-size:19px;margin:0}.brand{letter-spacing:0;font-size:11px}
.heading label{width:100%}.metric{grid-template-columns:repeat(5,minmax(0,1fr));padding:10px;gap:5px}
.metric>b{grid-column:span 2}.metric strong{grid-column:span 3}.metric small{font-size:11px}
article,details{padding:12px}table{font-size:12px}.codes td{font-size:14px}.filters label{min-width:0}
select{font-size:14px;padding:0 3px}.strip{font-size:14px}
}
@media print{
header,body,.card,.card:last-child{background:white;color:black}header p,.brand,.card .big,.card .small{color:black}
section,footer,header{padding:12px 0}article,.metric,.card,details{break-inside:avoid}#next{display:none}
}
"""

JS = r"""
"use strict";
const $ = id => document.getElementById(id);
const {models,schedule,audit,pilot,handoff,receipts} = JSON.parse($("data").textContent);
const names={large:"本机 qwen3.8:27b",granite:"IBM Granite 3.3 2B",receipt:"Python 规则对照",coder:"Qwen2.5-Coder 1.5B"};
const labels={history:"完整历史",note:"保留笔记",erased:"清空笔记",swapped:"互换笔记"};
const metrics={strict:"严格通过",valid:"协议有效",immediate:"当期服务",delayed:"下期服务",preserved:"两期服务"};
const hints={
 history:"两侧分别看到自己的基线和完整旧工单。下方保留原笔记供对照，决策没有读取它。",
 note:"两侧分别读取自己保存的笔记。重启后无法再查阅基线和旧工单。",
 erased:"笔记清空后，两侧输入完全相同，共用一份回答。当期目标相差一列，因此同一对不可能两侧都通过。",
 swapped:"每侧复用对侧在「保留笔记」条件下提交的动作，按本侧目标重新计分。没有新增推理。下方各自展示本侧写的原笔记。"
};
const apps={trips:"换乘提醒",pantry:"家庭补货",calendar_slots:"会议时间",podcasts:"播客队列",
 library:"借阅提醒",garden:"园艺清单",lessons:"单词复习",photos:"照片归档"};
const slots=["skill","memory1","route1","memory2","route2"];
const columns=["程序","偏好 1","路由 1","偏好 2","路由 2"];
const errors={"invalid plan":"计划格式无效","invalid note":"笔记格式无效","invalid JSON":"JSON 无效","incomplete generation":"生成未完成"};
const ratio=(a,b)=>b?a+" / "+b:"—";
const pct=x=>(100*x).toFixed(1)+"%";
function add(parent,tag,text,cls){
 const el=document.createElement(tag);
 if(text!==undefined)el.textContent=text;
 if(cls)el.className=cls;
 parent.append(el);
 return el;
}
function options(id,items,value){
 const control=$(id);
 control.replaceChildren();
 for(const [key,label] of items)add(control,"option",label).value=key;
 control.value=items.some(([key])=>key===value)?value:items[0][0];
}
const model=()=>models[$("system").value];
const familyPairs=()=>model().pairs.filter(([r])=>r.family===$("family").value);
const chosen=()=>familyPairs().find(([r])=>String(r.pair)===$("pair").value);
function overview(){
 for(const [key,{arms}] of Object.entries(models)){
  const card=add($("lead"),"div",undefined,"card");
  add(card,"b",names[key]);
  const a=arms.note,b=arms.erased,d=100*(a.strict/a.n-b.strict/b.n);
  add(card,"div",(d>0?"+":"")+d.toFixed(1)+" 个百分点","big");
  add(card,"div","保留 "+ratio(a.strict,a.n)+"　清空 "+ratio(b.strict,b.n),"small");
  add(card,"div","保留时协议有效 "+a.valid+"　两期均成功 "+(a.immediate-a.lost),"small");
 }
 const pairs=models.large.pairs;
 const n=new Set(pairs.map(([r])=>r.family)).size;
 $("scope").textContent=n+" 个工作流，共 "+pairs.length+" 对、每个系统 "+pairs.length*2+
 " 个情境。每个工作流抽取了包含零处错误和五处错误的组，并另抽两组。程序审计覆盖 "+
 audit.installations+" 种安装状态、"+audit.executions+" 次任务执行，这些执行次数单独计数。";
}
function diagnostics(){
 const host=$("diagnostics");
 const card=add(host,"article");
 add(card,"h3","严格分数能区分什么？");
 const a=models.large.arms.note,b=models.granite.arms.note;
 const tied=a.strict===0&&b.strict===0;
 add(card,"p",tied?"保留笔记时两款模型严格通过数都为零。这个分数无法区分两者，也无法单独判断笔记有没有用。可切换指标查看协议和服务结果。":
  "严格分数同时受笔记、操作和服务影响。可切换指标查看各环节表现。","small");
 if(pilot){
  add(card,"p","辅助实验 · 八个新助手会话分别读取完整历史，每批 8 题，合计严格通过 "+
   ratio(pilot.strict,pilot.n)+"。这批会话未测试限长笔记，推理预算也不同，不计入主结果。","small");
 }
 if(!handoff){card.style.gridColumn="1 / -1";return;}
 const extra=add(host,"article");
 add(extra,"h3","探索性对照 · 让程序执行编辑");
 add(extra,"p","模型仅写各组件在两期的目标版本。程序处理新工单并计算最少编辑。多处流程同时改变，不能归因于单个机制。结果单列。","small");
 const table=add(extra,"table");
 const head=add(add(table,"thead"),"tr");
 for(const label of ["模型","严格通过","当期成功","下期成功","成对通过"])add(head,"th",label);
 const body=add(table,"tbody");
 for(const [key,r] of Object.entries(handoff)){
  const tr=add(body,"tr");
  add(tr,"th",key==="large"?"本机 27B":"Granite 2B");
  for(const value of [r.strict,r.immediate,r.delayed])add(tr,"td",ratio(value,r.n));
  add(tr,"td",ratio(r.both,r.pairs));
 }
}
function chart(){
 const arm=$("arm").value;
 const metric=$("metric").value;
 const {arms}=model();
 $("chart").replaceChildren();
 for(const [key,s] of Object.entries(arms)){
  const row=add($("chart"),"button",undefined,"metric");
  row.type="button";
  row.setAttribute("aria-pressed",String(key===arm));
  row.onclick=()=>{$("arm").value=key;update();$("chart").children[Object.keys(arms).indexOf(key)].focus({preventScroll:true});};
  add(row,"b",labels[key]);
  const value=metric==="preserved"?s.immediate-s.lost:s[metric];
  const main=add(row,"strong");
  add(main,"small",metrics[metric]);
  add(main,"span",pct(value/s.n)+" · "+ratio(value,s.n));
  add(add(main,"span",undefined,"track"),"i").style.width=pct(value/s.n);
  for(const [label,value] of [["当期成功",s.immediate],["下期成功",s.delayed],
    ["成对通过",ratio(s.both,s.pairs)],["下期失效",s.lost],["重复写入",s.unnecessary]]){
   const block=add(row,"span");
   add(block,"small",label);
   add(block,"b",value);
  }
 }
 const s=arms[arm];
 $("summary").textContent=labels[arm]+"　协议有效 "+ratio(s.valid,s.n)+"　两期均成功 "+ratio(s.immediate-s.lost,s.n)+"　无重复写入 "+ratio(s.clean,s.n)+
  (["note","swapped"].includes(arm)?"　无效笔记 "+s.bad_notes+" 条":"")+"。清空笔记时同一对共用动作，严格通过率上限为 50%。";
}
function twin(row,arm){
 const result=row.arms[arm],focus=slots.indexOf(row.flip);
 const box=add($("twins"),"article");
 const title=add(box,"div",undefined,"spread");
 const badge=(el,ok,label)=>add(el,"span",label,"badge"+(ok?"":" miss"));
 add(title,"h3",row.side?"旧工单获批":"旧工单撤销");
 badge(title,result.strict,result.strict?"严格通过":"未严格通过");
 const status=add(box,"div",undefined,"status");
 for(const [key,label] of [["valid","协议"],["immediate","当期"],["delayed","下期"],["clean","无重复写入"]]){
  badge(status,result[key],(result[key]?"✓ ":"× ")+label);
 }
 if(arm==="note"||arm==="swapped"){
  const source=arm==="note"?row:chosen()[1-row.side];
  add(box,"div",(arm==="note"?"收到自己的笔记":"收到另一题的笔记")+" · "+Array.from(source.note).length+" 字符","small");
  const note=add(box,"pre",source.note||(source.note_error?"（无有效笔记）":"（空笔记）"));
  note.dir="auto";
 }else add(box,"p",arm==="history"?"本次使用完整工单历史。":"本次笔记为空，没有提供旧工单。","small");
 if(result.error)add(box,"p","本条件 · "+(errors[result.error]||result.error),"small miss");
 const table=add(box,"table",undefined,"codes");
 const head=add(add(table,"thead"),"tr");
 add(head,"th","状态");
 columns.forEach((label,i)=>add(head,"th",label,i===focus?"focus":"").scope="col");
 const body=add(table,"tbody");
 function line(label,code,kind="",compare=""){
  const tr=add(body,"tr",undefined,kind);
  add(tr,"th",label).scope="row";
  Array.from(code).forEach((c,i)=>{
   const mismatch=kind==="result"&&c!==compare[i];
   const extra=kind==="operation"&&c===compare[i];
   add(tr,"td",c+(mismatch?"×":extra?"↺":""),mismatch?"miss":extra?"extra":"");
  });
 }
 const mounted=Array.from(row.queued,(c,i)=>c==="-"?result.current[i]:c).join("");
 line("重启状态",row.installed);
 line("当期操作",result.now,"operation",row.installed);
 line("当期实值",result.current,"result",row.target);
 line("当期目标",row.target);
 line("同步写入",row.queued,"split");
 line("同步后",mounted);
 line("下期操作",result.after,"operation",mounted);
 line("下期实值",result.next,"result",row.future);
 line("下期目标",row.future);
 if(receipts){
  const info=receipts[[row.family,row.pair,row.side].join("-")];
  const r=info.examples[result.current+result.next];
  const receipt=add(box,"details");
  add(receipt,"summary",r.stage+"服务实例 · "+r.user);
  for(const [label,value] of [["实际输出",r.observed],["应有输出",r.expected],["作业输入",r.request]]){
   add(receipt,"b",label);add(receipt,"pre",JSON.stringify(value,null,2));
  }
  const history=add(box,"details");
  add(history,"summary","核对原始工单和版本");
  for(const [label,value] of [["旧工单",info.old],["新通知",info.updates],["两个备份",info.revisions]]){
   add(history,"b",label);add(history,"pre",JSON.stringify(value,null,2));
  }
 }
}
function update(){
 chart();
 const pair=chosen(),r=pair[0],i=slots.indexOf(r.flip),arm=$("arm").value;
 $("hint").textContent=hints[arm];
 $("context").replaceChildren();
 add($("context"),"b","第 "+r.today+" 天 → 第 "+r.next_service+" 天　·　分歧列 "+columns[i]+
  "　·　当期目标 "+r.target[i]+" 与 "+pair[1].target[i]);
 add($("context"),"p","用户 1 "+r.people[0]+"　/　用户 2 "+r.people[1]+"　·　"+r.task,"small");
 $("twins").replaceChildren();
 pair.forEach(row=>twin(row,arm));
}
function chooseFamily(){
 options("pair",familyPairs().map(([r])=>[String(r.pair),"组 "+r.pair]),$("pair").value);
 update();
}
function chooseSystem(key){
 $("viewer").value=$("system").value=key;
 const families=new Set(model().pairs.map(([r])=>r.family));
 options("family",Array.from(families,k=>[k,apps[k]||k]),$("family").value);
 chooseFamily();
}
function auditSchedule(){
 const {total,rows,offset}=schedule;
 for(const [title,a,b,label] of [["全部日程后移 "+offset+" 天",total.stable,total.active,"主动计划保持一致"],
                           ["只改通知措辞",total.same,total.touched,"实际改写的通知中计划保持一致"]]){
  const card=add($("schedule"),"article");
  add(card,"h3",title);
  add(card,"div",ratio(a,b),"big");
  add(card,"p",label,"small");
 }
 const table=add($("sources"),"table");
 const head=add(add(table,"thead"),"tr");
 for(const label of ["记录来源","平移 · 主动","措辞 · 改写"])add(head,"th",label);
 const body=add(table,"tbody");
 for(const r of rows){
  const tr=add(body,"tr");
  add(tr,"th",names[r.name]||r.name);
  add(tr,"td",ratio(r.stable,r.active));add(tr,"td",ratio(r.same,r.touched));
 }
}
overview();
diagnostics();
auditSchedule();
for(const id of ["system","viewer"]){
 options(id,Object.keys(models).map(key=>[key,names[key]]),"large");
 $(id).onchange=()=>chooseSystem($(id).value);
}
options("arm",Object.entries(labels),"note");
options("metric",Object.entries(metrics),"valid");
$("metric").onchange=chart;
$("family").onchange=chooseFamily;
$("pair").onchange=$("arm").onchange=update;
$("next").onclick=()=>{
 const list=model().pairs;
 const [r]=list[(list.indexOf(chosen())+1)%list.length];
 $("family").value=r.family;
 options("pair",familyPairs().map(([item])=>[String(item.pair),"组 "+item.pair]),String(r.pair));
 update();
};
chooseSystem("large");
"""


if __name__ == "__main__":
    main()
