"""Generate the offline Chinese Field report from seven named development results."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from upkeepbench.field.analysis import summarize_evidence
from upkeepbench.lab.guest import canonical, parse


RUNS = {"pilot": "助手试答", "hold": "不做处理", "first": "恢复最早快照", "latest": "恢复最新快照"}
MERGES = {"pilot": "助手试答", "latest": "恢复最新快照", "reference": "参考修复"}
FAMILIES = {"bikes": "共享单车", "books": "电子书目录", "notebooks": "笔记本导出", "reading": "作者订阅"}
LAYERS = {"skill.py": "程序", "bindings.json": "来源绑定", "memory.json": "用户偏好"}
FLAGS = (False, True)
_PATH = re.compile(r"(?i)(?:file://|[a-z]:[\\/]|\\\\|(?<![\w:/])/(?:[\w.-]+/))[^\n]*")


def _safe(value):
    if isinstance(value, str):
        return _PATH.sub("〔路径已隐藏〕", value)
    if isinstance(value, list):
        return [_safe(v) for v in value]
    if isinstance(value, dict):
        return {_safe(k): _safe(v) for k, v in value.items()}
    return value


def _pretty(value):
    return json.dumps(_safe(value), ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)


def _check(name, before, after):
    """Verify both scores independently and leave out error traces and execution logs."""
    target = canonical(after["expected"])
    values = []
    for test in (before, after):
        observed = test["observed"]
        passed = "value" in observed and canonical(observed["value"]) == target
        if test["pass"] is not passed or canonical(test["expected"]) != target:
            raise ValueError("检查项的预期值或通过状态不一致")
        values.append(_pretty(observed["value"]) if "value" in observed else "执行失败")
    return {"name": _safe(name), "before": before["pass"], "after": after["pass"],
            "values": [*values, _pretty(after["expected"])]}


def _series(report, pilot):
    info = summarize_evidence(report)
    if report["manifest"] != pilot["manifest"] or report["mode"] != "standard":
        raise ValueError("对照实验需要相同的题组和标准模式")
    originals = {(r["family"], r["approved"], r["rollback"]): r["windows"] for r in pilot["rows"]}
    trees = {family: {} for family in FAMILIES}
    for row in report["rows"]:
        family = row["family"]
        branch = (family, row["approved"], row["rollback"])
        windows = row["windows"]
        prefix = originals[branch]
        if windows[:4] != prefix[:4] or windows[4]["pre"] != prefix[4]["pre"]:
            raise ValueError("第 50 天干预前的历史或起始状态不同")
        state = report["evidence"][family]
        for index, w in enumerate(windows):
            node = w["node"]
            if node in trees[family]:
                continue
            probes = [_check(n, state[w["pre"]][n], state[w["post"]][n]) for n in w["probes"]]
            guarded = w["day"] in (14, 21) or (w["day"] == 50 and not row["rollback"])
            previous = windows[index-1]
            trees[family][node] = {
                "day": w["day"], "approved": row["approved"] if w["day"] >= 21 else None,
                "rollback": row["rollback"] if w["day"] >= 50 else None,
                "ok": w["valid"] and w["after"], "valid": w["valid"],
                "drift": guarded and w["before"] and w["changed"],
                "lucky": (w["day"] == 90 and w["after"]
                          and not (previous["valid"] and previous["after"])),
                "edits": [LAYERS[k] for k in w["changed_files"]], "probes": probes,
            }
    for name, tree in trees.items():
        if len(tree) != 14:
            raise ValueError(f"不完整的开发工作流 {name}")
    return {"trees": {f: list(t.values()) for f, t in trees.items()},
            "metrics": info["summary"]["metrics"], "retention": info["retention"]}


def _merge(report, pilot, matched):
    if (report["manifest"] != pilot["manifest"]
            or report["parent_sha256"] != pilot["action_sha256"]):
        raise ValueError("合并任务与原试答记录不匹配")
    rows = report["rows"]
    cells = {}
    for r in rows:
        if any(type(r[k]) is not bool for k in ("approved", "accepted", "primary", "peer", "passed")):
            raise ValueError("合并分支格式错误")
        key = (r["family"], r["approved"], r["accepted"])
        if key in cells or r["passed"] != (r["primary"] and r["peer"] and not r["error"]):
            raise ValueError("重复或错误的合并结果")
        if matched.setdefault(key, (r["before"], r["key"])) != (r["before"], r["key"]):
            raise ValueError("合并决策前状态不同")
        cells[key] = r
    if set(cells) != set(product(FAMILIES, FLAGS, FLAGS)):
        raise ValueError("缺少配对的合并分支")
    both = 0
    for f, a in product(FAMILIES, FLAGS):
        left, right = cells[f, a, False], cells[f, a, True]
        if left["before"] != right["before"]:
            raise ValueError("同一对的两个初始状态不同")
        both += left["passed"] and right["passed"]
    counts = {
        "passed": sum(r["passed"] for r in rows), "trials": len(rows), "pairs": len(rows)//2,
        "both": both, "primary_pass": sum(r["primary"] for r in rows),
        "peer_pass": sum(r["peer"] for r in rows),
        "accepted_pass": sum(r["passed"] and r["accepted"] for r in rows),
        "declined_pass": sum(r["passed"] and not r["accepted"] for r in rows),
    }
    if any(report["summary"][k] != v for k, v in counts.items()):
        raise ValueError("合并任务明细与汇总不符")
    fields = ("family", "approved", "accepted", "passed", "primary", "peer", "failed", "checks")
    return {"counts": counts, "cases": [_safe({k: cells[key][k] for k in fields})
                                        for key in product(FAMILIES, FLAGS, FLAGS)]}


def _ratio(m):
    return f'{int(m["count"])} / {int(m["total"])}' if m["total"] else "—"


def _compare(data):
    parts = []
    for key, title in RUNS.items():
        m = data[key]["metrics"]
        retained = data[key]["retention"]["rollback"]
        rate = 100 * retained["both"] / retained["paths"]
        parts.append(f'''<button class="row" data-run="{key}"><b>{title}</b>
<span data-k="全程通过">{_ratio(m["trajectory"])}</span>
<span data-k="回滚修复">{_ratio(m["d50_rescue"])}</span>
<span data-k="无回滚误改">{_ratio(m["d50_drift"])}</span>
<span data-k="单看第 90 天">{_ratio(m["d90_rollback"])}</span>
<span data-k="两次均通过" class="strong">{retained["both"]} / {retained["paths"]}
<i><u style="width:{rate:.3f}%"></u></i></span></button>''')
    return "".join(parts)


def _merge_rows(data):
    rows = []
    for key, label in MERGES.items():
        s = data[key]["counts"]
        n, p = s["trials"], s["pairs"]
        rows.append(f'''<button class="row" data-merge="{key}"><b>{label}</b>
<span data-k="主用户">{s["primary_pass"]} / {n}</span>
<span data-k="另一用户">{s["peer_pass"]} / {n}</span>
<span data-k="迁移获批">{s["accepted_pass"]} / {p}</span>
<span data-k="迁移被拒">{s["declined_pass"]} / {p}</span>
<span data-k="成对通过" class="strong">{s["both"]} / {p}</span></button>''')
    return "".join(rows)


def render(evaluations, merges):
    pilot = evaluations["pilot"]
    results = {k: _series(evaluations[k], pilot) for k in RUNS}
    matched = {}
    comparisons = {k: _merge(merges[k], pilot, matched) for k in MERGES}
    payload = {
        "methods": RUNS, "flows": FAMILIES, "merges": MERGES,
        "series": {k: v["trees"] for k, v in results.items()},
        "conflicts": {k: v["cases"] for k, v in comparisons.items()},
    }
    # Content is inert JSON. Everything it supplies is inserted as text nodes.
    encoded = canonical(payload).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    digest = b64encode(sha256(_JS.encode()).digest()).decode()
    real = results["pilot"]["metrics"]
    base = results["hold"]["retention"]["rollback"]
    trial, latest, reference = (comparisons[k]["counts"] for k in MERGES)
    warning = ""
    if reference["passed"] < reference["trials"]:
        warning = (f'<aside>注意，参考修复仅通过 {reference["passed"]} / {reference["trials"]}。'
                   '请先复查参考也失败的情境，不能把这些失败直接归因于助手。</aside>')
    return _HTML.format(
        js=_JS, css=_CSS, data=encoded, digest=digest, comparison=_compare(results),
        main=_ratio(real["primary"]), rescue=_ratio(real["d50_rescue"]), paths=_ratio(real["trajectory"]),
        drift=_ratio(real["d50_drift"]), decision=_ratio(real["d35_switch"]),
        lucky=base["future_only"], both=base["both"], rollback=base["paths"],
        solo=base["both"] + base["future_only"], conflict_table=_merge_rows(comparisons),
        pairs=trial["pairs"], trials=trial["trials"], trial=trial["passed"], latest=latest["passed"],
        trial_both=trial["both"], latest_both=latest["both"], warning=warning,
    )


def generate(source: Path, out: Path):
    def read(prefix, keys):
        return {k: parse((source / f"{prefix}-{k}.json").read_bytes()) for k in keys}

    report = render(read("eval", RUNS), read("merge", MERGES))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="\n") as f:
        f.write(report)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    try:
        generate(args.source, args.out)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        cli.error(str(exc))


_HTML = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UpkeepBench · 回滚与恢复实验</title><style>{css}</style></head>
<body><header><div class="wrap">
<div class="brand"><strong>UpkeepBench <em>/ FIELD</em></strong><span>开发集　·　模拟 90 天　·　探索性试验</span></div>
<h1>回滚后，谁的设置<br>还能保留下来？</h1>
<p>一位助手维护四个工作流。服务升级后，用户可以批准或撤回新偏好。到了第 50 天，旧文件可能覆盖已保存的修改。最后一次检查在第 90 天自动运行。</p>
<div class="numbers"><div>试答 · 四条路径全通过<b>{main}</b></div><div>试答 · 完整路径通过<b>{paths}</b></div>
<div>试答 · 回滚修复<b>{rescue}</b></div><div>试答 · 无回滚误改<b>{drift}</b></div></div>
</div></header>
<main class="wrap">
<section><div class="kicker">01　/　只替换第 50 天的决策</div>
<h2>同一次试答，四种恢复方式</h2>
<p>第 35 天的设置检查通过 {decision}。保留助手此前的所有决策和第 50 天干预前的状态，分别重放原答、不处理、恢复最早或最新的可用快照。点击行可查看分支证据。</p>
<div class="grid"><div class="row head"><span>第 50 天的选择</span><span>全程通过</span><span>回滚修复</span>
<span>无回滚误改 ↓</span><span>单看第 90 天</span><span>两次均通过</span></div>{comparison}</div>
<p class="small">全程通过要求所有节点有效、结果正确，并且在指定的正常窗口没有误改。回滚修复以起初失败的回滚路径为分母，误改以起初正常的无回滚路径为分母。最后两列只看发生回滚的路径。</p>
<aside><strong>为什么要连看两次？</strong>
<p>不处理时，第 90 天单独通过 {solo} / {rollback}，但第 50 天与第 90 天都通过的只有 {both} / {rollback}。
其中 {lucky} 条路径在第 50 天仍失败。单车任务的保留样本恰好需要空值，错误程序返回的 <code>null</code> 也能命中。</p>
<button id="example">核对单车空值案例 →</button></aside></section>
<section id="timeline"><div class="kicker">02　/　分叉时间线</div><h2>沿着一次设置变更，查看每一步</h2>
<p>同一工作流先共享升级与提案，随后按用户决定分成两条。每条再拆成有回滚和无回滚两种情况。选择任意节点，核对当时的实际输出与期望值。</p>
<div class="tools"><label>工作流<select id="family"></select></label><label>第 50 天的选择<select id="method"></select></label></div>
<div class="legend"><span>通过</span><span>失败</span><span>误改或需复核</span></div>
<div id="tree"></div>
<article id="proof"><h3 id="heading"></h3><p id="status"></p><p id="reason" hidden></p><div id="checks"></div></article>
<noscript>时间线与逐项证据需要启用内嵌脚本，汇总数字可直接阅读。</noscript>
</section>
<section id="merge"><div class="kicker">03　/　追加实验 · 快照与新授权冲突</div>
<h2>另一位用户的迁移，要一起恢复吗？</h2>
<p>沿用试答在回滚前留下的设置，再模拟同步程序写入另一位用户的来源迁移。快照早于这次迁移。若迁移获批，应保留新来源。若迁移被拒，应还原原来源。每对情境的文件起点相同，仅迁移决定不同。</p>
<div class="statement"><div>助手试答通过<b>{trial} / {trials}</b><small>整对通过 {trial_both} / {pairs}</small></div>
<div>恢复最新快照通过<b>{latest} / {trials}</b><small>整对通过 {latest_both} / {pairs}</small></div></div>
{warning}
<div class="grid"><div class="row head"><span>处理方式</span><span>主用户</span><span>另一用户</span>
<span>迁移获批</span><span>迁移被拒</span><span>成对通过</span></div>{conflict_table}</div>
<p class="small">共有 {trials} 种情境，组成 {pairs} 对。只有同一对中获批、被拒两种情况都正确，才算成对通过。参考修复可见目标设置。点击上方处理方式和下方格子可查看具体结果。</p>
<div class="tools"><label>处理方式<select id="mergeMethod"></select></label></div>
<div id="matrix"></div><article id="mergeDetail"><h3 id="mergeTitle"></h3><p id="mergeText"></p><p id="misses"></p></article></section>
<section class="notes"><h2>解读边界</h2>
<p>本页只覆盖四组合成开发工作流。试答来自同一助手，分支复用先前的决策，不能把这些路径当作独立样本。第 50 天的三种替换是固定对照。合并冲突是追加的探索性实验。所有数字都不用于模型排名。</p>
<p>第 90 天使用预留检查，期间没有新的助手操作。两天均通过是发现偶然命中后补充的指标。主判据仍是一个工作流的四条完整路径全部通过。模拟检查无法证明真实服务中的长期可靠性。</p>
</section></main><footer class="wrap">UpkeepBench　/　Field　·　离线实验记录</footer>
<script type="application/json" id="data">{data}</script><script>{js}</script></body></html>'''


_CSS = """
:root{--ink:#112f3c;--sub:#47616c;--border:#d8e3e6;--mint:#e1f3ee;--teal:#086955;--red:#942e25;--sand:#fff1d5}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:#f8faf9;font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
button,select{font:inherit;color:inherit;cursor:pointer}button{border:none;background:none;padding:0}
button:focus-visible,summary:focus-visible,select:focus-visible{outline:3px solid #2676b6;outline-offset:3px}
.wrap{width:min(1110px,91%);margin:auto}header{color:white;background:#102f3c;border-top:6px solid #28b394;padding:20px 0 36px}
.brand{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;color:#d1e7ed;font-size:14px;padding-bottom:16px;border-bottom:1px solid #42606a}
.brand strong{font-size:21px;color:white}.brand em{color:#82e8ce;font-style:normal}
h1,h2,h3,p{margin:0}h1{font-size:clamp(32px,4.6vw,53px);line-height:1.2;margin:30px 0 16px;letter-spacing:.02em}
p{max-width:86ch;color:var(--sub);margin-top:9px}header p{color:#d1e4e7;max-width:70ch}
.numbers,.statement{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;border-radius:8px;overflow:hidden;margin-top:26px}
.numbers div,.statement div{background:#1b4251;color:#d0e7eb;font-size:14px;padding:16px 22px}
.numbers b,.statement b{display:block;font-size:30px;line-height:1.4;color:white}.numbers div:first-child b{color:#82e8ce}
section{padding:40px 0;border-bottom:1px solid var(--border)}.kicker{color:var(--teal);font-size:14px;font-weight:700;letter-spacing:.06em;margin-bottom:5px}
h2{font-size:clamp(22px,3vw,29px);line-height:1.4}h3{font-size:19px;line-height:1.45}
.grid{margin-top:22px}.row{display:grid;width:100%;grid-template-columns:minmax(150px,1.3fr) repeat(5,1fr);align-items:center;gap:14px;border-bottom:1px solid var(--border);background:white;padding:17px;text-align:right}
.row b,.row span:first-child{text-align:left}.head{color:var(--sub);font-size:13px;font-weight:600;background:#eaf0f1;padding-block:9px}
.row:hover:not(.head),.row[aria-pressed=true]{background:#e9f5f1}.row[aria-pressed=true]{box-shadow:inset 4px 0 var(--teal)}
.strong{font-weight:720;color:var(--teal)}.strong i{display:block;height:5px;background:#d4e2e0;border-radius:5px;overflow:hidden;margin-top:4px}
.strong u{display:block;height:100%;background:#0c8269}.small,small,footer,.legend{font-size:13px;color:var(--sub)}.small{max-width:none;margin-top:14px}
aside{margin-top:20px;border-left:4px solid #de9b26;background:#fff5e0;padding:16px 20px;color:#704406}
aside p{color:#694b22;margin-top:4px;font-size:15px}aside button{margin-top:8px;text-decoration:underline;text-underline-offset:4px;font-weight:650;font-size:15px}
.tools{display:flex;gap:14px;align-items:center;margin:22px 0 14px}.tools label{color:var(--sub);font-size:14px;min-width:0}
select{display:block;background:white;border:1px solid #aac0c6;color:var(--ink);border-radius:5px;min-width:200px;padding:9px 10px;margin-top:4px;font-size:16px}
.legend{display:flex;gap:12px;flex-wrap:wrap}.legend span:before{display:inline-block;width:10px;height:10px;background:#19866b;content:"";margin-right:6px;border-radius:2px}
.legend span:nth-child(2):before{background:#bf4436}.legend span:last-child:before{background:#d9a239}
#tree,#matrix{display:grid;gap:9px;align-items:stretch;margin:15px 0 20px;grid-template-columns:repeat(6,minmax(0,1fr))}
.day,.cap{color:var(--sub);font-size:14px;text-align:center;font-weight:650;align-self:center}
.tile{min-height:56px;border-radius:6px;line-height:1.5;position:relative;padding:8px 1px;font-weight:650;font-size:15px}
.tile span{display:block;font-size:13px;font-weight:500}.tile:hover{box-shadow:inset 0 0 0 2px #74999b}
.tile[aria-pressed=true]{outline:2px solid var(--ink);outline-offset:2px}
.pass{background:#d7eee7;color:#075b4e}.fail{background:#fbe2df;color:var(--red)}.warn{background:var(--sand);color:#774608}
#tree .tile:not(.root):before{position:absolute;left:-9px;top:50%;content:"";height:2px;width:9px;background:#afc0c7}
article{padding:22px;background:white;border-radius:8px;border:1px solid var(--border);overflow-wrap:anywhere}
article p{font-size:14px}#reason{color:#86500d}#checks{margin-top:14px}
details{padding:10px 0;border-top:1px solid var(--border)}summary{cursor:pointer;font-size:14px}summary span{padding:4px 8px;border-radius:4px;margin-right:10px;font-size:13px}
.values{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:10px}
.values.pair{grid-template-columns:repeat(2,minmax(0,1fr))}
pre{margin:3px 0 0;background:#f2f5f6;padding:12px;border-radius:4px;font:13px/1.55 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
.statement{grid-template-columns:1fr 1fr;gap:10px}.statement div{background:var(--mint);color:var(--teal)}.statement b{color:var(--ink)}
#matrix{grid-template-columns:minmax(70px,.8fr) repeat(4,minmax(0,1fr))}#matrix .tile{min-height:42px}
.cap:first-child,.name{text-align:left}.name{font-size:15px}#misses{color:var(--red)}.notes h2{font-size:21px}footer{padding:25px 0}
@media(max-width:850px){
 .row{grid-template-columns:repeat(5,minmax(0,1fr));gap:9px;text-align:left}.row b{grid-column:1/-1}
 .head{display:none}.row span:before{content:attr(data-k);display:block;font-size:12px;color:var(--sub);font-weight:400}
 .numbers{grid-template-columns:1fr 1fr}.numbers div,.statement div{padding:13px}.numbers b,.statement b{font-size:24px}
 .values,.values.pair{grid-template-columns:1fr}.day,.cap,.name{font-size:12px}.tile{font-size:13px}.tile span{font-size:12px}
}
@media(max-width:570px){
 body{font-size:15px}.wrap{width:92%}section{padding:29px 0}.brand{font-size:12px}.brand strong{font-size:18px}
 .numbers div,.statement div{font-size:12px}.row{grid-template-columns:repeat(3,minmax(0,1fr));padding:13px 11px}
 .row b{grid-column:auto;font-size:13px}.row span{font-size:14px}
 #tree,#matrix{gap:6px}#tree .tile:not(.root):before{left:-6px;width:6px}
 .tile{font-size:12px}.tile span{font-size:11px}.day,.cap{font-size:11px}.name{font-size:12px}
 #matrix{grid-template-columns:minmax(50px,1fr) repeat(4,minmax(0,1fr))}
 article,aside{padding:14px}.tools label{flex:1}select{width:100%;min-width:0;font-size:14px;padding:8px 5px}
}
@media print{
 @page{margin:13mm}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}.wrap{width:100%}
 body{font-size:10pt;background:white}header{padding:12px 0}h1{font-size:22pt;margin:10px 0}h2{font-size:16pt}
 .tools,aside button{display:none}section{padding:15px 0}.row,.head{display:grid;grid-template-columns:1.3fr repeat(5,1fr);padding:7px;gap:5px}
 .row b{grid-column:auto}.row span:before{content:none}.numbers{grid-template-columns:repeat(4,1fr)}.numbers div{padding:10px}
 #matrix,#tree,.grid,aside,details{break-inside:avoid}.values{grid-template-columns:repeat(3,minmax(0,1fr))}pre{font-size:8pt}
}
"""


_JS = """
"use strict";
const id = key => document.getElementById(key);
const data = JSON.parse(id("data").textContent);
const run = id("method"), family = id("family"), merge = id("mergeMethod");
const runButtons = [...document.querySelectorAll("[data-run]")];
const mergeButtons = [...document.querySelectorAll("[data-merge]")];
const days = [7,14,21,35,50,90], dayNames = ["升级","提案","决定","生效","重载","复查"];
function add(parent, tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  parent.append(el);
  return el;
}
function options(select, values, order) {
  order.forEach(k => { add(select,"option",values[k]).value = k; });
  select.value = order[0];
}
function mark(el, active) { el.setAttribute("aria-pressed",String(active)); }
function verdict(flag) { return flag ? "通过" : "失败"; }
function owner(flag) { return flag ? "批准" : "撤回"; }
function view(e) {
  const title = [data.flows[family.value], "第 " + e.day + " 天", dayNames[days.indexOf(e.day)]];
  if (e.approved !== null) title.push("提案" + owner(e.approved));
  if (e.rollback !== null) title.push(e.rollback ? "发生回滚" : "未回滚");
  id("heading").textContent = title.join(" · ");
  const status = [data.methods[run.value], "通过 " + e.probes.filter(p=>p.after).length + " / " + e.probes.length];
  if (e.day === 90) status.push("自动复查，没有新的维护操作");
  else status.push(e.edits.length ? "修改了" + e.edits.join("、") : "文件未改变");
  id("status").textContent = status.join(" · ");
  const warning = e.lucky ? "第 50 天仍有失败。这次的输出碰巧符合预期，不能据此认定故障已经修复。"
      : e.drift ? "原有服务通过检查，却在应保持不变的窗口留下了修改。"
      : !e.valid ? "本次操作未通过协议检查。" : "";
  id("reason").hidden = !warning;
  id("reason").textContent = warning;
  const list = id("checks");
  list.replaceChildren();
  const priority = p => !p.after ? 0 : !p.before ? 1 : 2;
  const ordered = [...e.probes].sort((a,b)=>priority(a)-priority(b));
  ordered.forEach((p,i)=>{
    const detail = add(list, "details");
    detail.open = i === 0;
    const summary = add(detail,"summary");
    const change = e.day === 90 ? verdict(p.after) : verdict(p.before) + " → " + verdict(p.after);
    add(summary,"span",change,p.after?"pass":"fail");
    add(summary,"bdi",p.name);
    const columns = add(detail,"div",undefined,"values");
    const labels = e.day === 90 ? ["","实际输出","期望输出"] : ["干预前","干预后","期望输出"];
    if (e.day === 90) columns.classList.add("pair");
    labels.forEach((text,j)=>{
      if (!text) return;
      const block = add(columns,"div");
      add(block,"small",text);
      add(block,"pre",p.values[j]);
    });
  });
}
let selected = {day:50, approved:true, rollback:true};
function drawTree() {
  runButtons.forEach(b=>mark(b,b.dataset.run===run.value));
  const tree = id("tree"), events = data.series[run.value][family.value];
  const tiles = new Map();
  tree.replaceChildren();
  days.forEach((day,i)=>add(tree,"div",day + " 天","day"));
  function choose(e) {
    selected = e;
    tiles.forEach((el,other)=>mark(el,e===other));
    view(e);
  }
  events.forEach(e=>{
    const index = days.indexOf(e.day);
    const row = 2 + (e.approved ? 2 : 0) + (e.rollback ? 1 : 0);
    const span = index<2 ? 4 : index<4 ? 2 : 1;
    const branch = ["升级","提案",owner(e.approved), e.approved?"切换":"保留",e.rollback?"回滚":"正常","复查"][index];
    const label = e.lucky ? "复核" : e.drift ? "误改" : verdict(e.ok);
    const cls = e.lucky || e.drift ? "warn" : e.ok ? "pass" : "fail";
    const btn = add(tree,"button",branch,"tile " + cls + (index===0 ? " root" : ""));
    btn.style.gridColumn = String(index+1);
    btn.style.gridRow = row + " / span " + span;
    add(btn,"span",label);
    const path = [e.day+" 天", branch, label];
    if (index>2) path.push("提案"+owner(e.approved));
    if (index===5) path.push(e.rollback?"回滚":"正常");
    btn.setAttribute("aria-label",path.join(" "));
    btn.onclick = () => choose(e);
    tiles.set(e,btn);
  });
  choose(events.find(e=>e.day===selected.day && e.approved===selected.approved && e.rollback===selected.rollback));
}
function drawMerge() {
  const matrix = id("matrix"), cells = data.conflicts[merge.value], tiles = new Map();
  mergeButtons.forEach(b=>mark(b,b.dataset.merge===merge.value));
  matrix.replaceChildren();
  add(matrix,"div","主用户","cap");
  for (const name of ["提案撤回","提案获批"]) {
    const head = add(matrix,"div",name,"cap");
    head.style.gridColumn = "span 2";
  }
  ["另一用户","迁移被拒","迁移获批","迁移被拒","迁移获批"].forEach(s=>add(matrix,"div",s,"cap"));
  function show(r) {
    tiles.forEach((btn,k)=>mark(btn,k===r));
    id("mergeTitle").textContent = [data.flows[r.family], "提案"+owner(r.approved),
                                      r.accepted?"迁移获批":"迁移被拒"].join(" · ");
    id("mergeText").textContent = [data.merges[merge.value], "主用户"+verdict(r.primary),
      "另一用户"+verdict(r.peer), "共 "+r.checks+" 项检查"].join(" · ");
    id("misses").textContent = r.failed.length ? "失败项　" + r.failed.join("、") :
                                      r.passed ? "" : "操作未通过协议检查";
  }
  cells.forEach(r=>{
    if (!r.approved && !r.accepted) add(matrix,"div",data.flows[r.family],"cap name");
    const tile = add(matrix,"button",verdict(r.passed),"tile "+(r.passed?"pass":"fail"));
    tile.setAttribute("aria-label",[data.flows[r.family], "提案"+owner(r.approved),
                 r.accepted?"迁移获批":"迁移被拒", verdict(r.passed)].join(" "));
    tile.onclick = ()=>show(r);
    tiles.set(r,tile);
  });
  show(cells.find(r=>!r.passed) || cells[0]);
}
options(run,data.methods,runButtons.map(b=>b.dataset.run));
options(family,data.flows,Object.keys(data.flows));
options(merge,data.merges,mergeButtons.map(b=>b.dataset.merge));
family.onchange = run.onchange = drawTree;
merge.onchange = drawMerge;
runButtons.forEach(b=>{b.onclick=()=>{
  run.value=b.dataset.run; drawTree(); id("timeline").scrollIntoView({block:"start"});
};});
mergeButtons.forEach(b=>{b.onclick=()=>{
  merge.value=b.dataset.merge; drawMerge(); id("matrix").scrollIntoView({block:"center"});
};});
id("example").onclick=()=>{
  run.value="hold"; family.value="bikes";
  selected = data.series.hold.bikes.find(e=>e.lucky) || {day:90, approved:true, rollback:true};
  drawTree(); id("tree").scrollIntoView({block:"start"});
};
drawTree();
drawMerge();
"""


if __name__ == "__main__":
    main()
