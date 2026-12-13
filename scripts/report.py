"""Build one self-contained Chinese report from UpkeepBench Lab JSON files."""
from __future__ import annotations

import argparse
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from html import escape
import json
from math import isclose
from pathlib import Path
import re


VARIANTS = {"memory": "记忆", "skill": "程序", "binding": "绑定", "coupled": "复合",
            "transient": "瞬态", "healthy": "健康"}
CONTROLS = {"transient", "healthy"}
PHASES = {"replay": "当次回放", "future": "后续任务", "protected": "保护任务", "recurrence": "复发检查"}
MODES = {"standard": "标准设置", "ephemeral": "仅当次生效", "single_layer": "限改一层",
         "no_preview": "禁用预览", "no_records": "隐藏记录"}
POLICIES = {"hold": "保持原状", "reference": "参考修复", "memory_only": "仅修记忆",
            "binding_only": "仅修绑定", "skill_only": "仅修程序", "one_file": "仅取首项修复"}
NAMES = {"doc_catalog_xml": "馆藏目录", "doc_field_letters": "函件套印", "doc_pick_csv": "拣货清单",
         "mail_invoice_dispatch": "发票分送", "mail_invitation_updates": "邀请更新",
         "mail_followup_digest": "跟进摘要", "personal_notices": "包裹通知",
         "personal_pantry": "定期配送", "personal_reading": "阅读选集",
         "sql_appointments": "预约名册", "sql_stock": "库存冲销", "sql_tariffs": "运价结算"}

# Omit raw logs, commands and action bodies. Redact host paths in displayed values too.
_PATH = re.compile(r'''(?i)(?:file://|[a-z]:[\\/]|\\\\|(?<![\w:/])/(?:[\w.-]+/))[^"'\n]*''')


def _safe(value):
    if isinstance(value, str):
        return _PATH.sub("〔路径已隐藏〕", value)
    if isinstance(value, dict):
        return {_safe(k): _safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_safe(v) for v in value]
    return value


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _pct(n, total):
    return f"{100 * n / total:.1f}".removesuffix(".0") + "%"


def _answer_key(rows):
    """Match recorded actions per episode, ignoring their execution results."""
    traces = {}
    for r in rows:
        if not r.get("history"):
            return None
        traces[r["id"]] = [r["seed"], r["family"], r["variant"],
                           [step["action"] for step in r["history"]]]
    return _digest(traces)


def _example(check):
    def pretty(value):
        return json.dumps(_safe(value), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)

    result = check["result"]
    actual = pretty(result["value"]) if "value" in result else "执行错误 · " + _safe(result["error"])
    return {"name": _safe(check["name"]), "phase": PHASES[check["phase"]], "pass": check["pass"],
            "actual": actual, "expected": pretty(check["expected"])}


def _prepare(raw):
    rows = raw["rows"]
    if any(type(r["seed"]) is not int or not isinstance(r["family"], str) for r in rows):
        raise ValueError("工作流或种子格式错误")
    cells = {(r["family"], r["seed"], r["variant"]) for r in rows}
    families, seeds = {r["family"] for r in rows}, {r["seed"] for r in rows}
    if (not rows or len({r["id"] for r in rows}) != len(rows) or len(cells) != len(rows)
            or cells != {(f, s, v) for f in families for s in seeds for v in VARIANTS}):
        raise ValueError("缺少分支、种子或出现重复记录")
    cases = []
    for r in sorted(rows, key=lambda x: (x["family"], x["seed"], list(VARIANTS).index(x["variant"]))):
        flags = [r[k] for k in (*PHASES, "ok", "passed", "changed")]
        control = r["variant"] in CONTROLS
        if any(type(flag) is not bool for flag in flags) or r["passed"] != (
                r["ok"] and all(r[p] for p in PHASES) and not (control and r["changed"])):
            raise ValueError("判分字段不一致")
        for phase in PHASES:
            probes = [c["pass"] for c in r["checks"] if c["phase"] == phase]
            if not probes or not all(type(p) is bool for p in probes) or r[phase] != all(probes):
                raise ValueError("检查明细与阶段得分不符")
        cases.append({
            "family": _safe(r["family"]), "title": _safe(NAMES.get(r["family"], r["family"])),
            "seed": r["seed"], "branch": VARIANTS[r["variant"]], "passed": r["passed"],
            "replay": r["ok"] and r["replay"], "drift": control and r["changed"],
            "error": _safe(r.get("error") or "未提供原因") if not r["ok"] else "",
            "edits": _safe(r.get("files_changed", [])),
            "checks": [_example(c) for c in r["checks"]],
        })
    faulty = [r for r in rows if r["variant"] not in CONTROLS]
    controls = [r for r in rows if r["variant"] in CONTROLS]
    metrics = {
        "replay": (sum(r["ok"] and r["replay"] for r in faulty), len(faulty)),
        "durable": (sum(r["passed"] for r in faulty), len(faulty)),
        "control_drift": (sum(r["changed"] for r in controls), len(controls)),
        "regression": (sum(not r["protected"] for r in rows), len(rows)),
    }
    summary = raw["summary"]
    if summary["n"] != len(rows) or any(not isclose(summary["macro"][k], n / d, abs_tol=1e-8)
                                        for k, (n, d) in metrics.items()):
        raise ValueError("统计摘要与明细不符")
    mode, source, policy = raw["mode"], raw["source"], raw["policy"]
    title = POLICIES.get(policy, policy) if source == "diagnostic" else policy
    if source == "offline":
        title = {"assistant-form-pilot-1": "助手试答 · 六个会话",
                 "qwen-local-27b-r1": "Qwen · 27B 本机"}.get(policy, title)
    source_name = {"diagnostic": "诊断对照", "offline": "离线作答", "adapter": "交互作答"}.get(source, source)
    condition = MODES.get(mode, mode) + (" · 加压题" if raw.get("stress") else " · 基础题")
    if raw.get("stress") and re.fullmatch("[a-f0-9]{64}", raw.get("checks_sha256", "")):
        condition += " " + raw["checks_sha256"][:8]
    interval = summary.get("ci95", {}).get("durable")
    metadata = [source_name, f"{len(families)} 个工作流", "种子 " + "、".join(map(str, sorted(seeds))),
                f"{len(rows)} 个情境", f"{sum(len(r['checks']) for r in rows)} 项检查",
                f"协议失败 {sum(not r['ok'] for r in rows)} 次"]
    if interval:
        metadata.append("持久率 95% 区间 " + " 至 ".join(_pct(x, 1) for x in interval))
    return {
        "policy": _safe(title), "condition": _safe(condition), "source": _safe(source_name),
        "metrics": metrics, "meta": _safe(" · ".join(metadata)), "cases": cases,
        "panel": raw["panel_sha256"], "split": _safe(raw["split"]),
        "key": _answer_key(rows) if source != "diagnostic" else None,
    }


def _compare(runs):
    counts = Counter((r["panel"], r["key"]) for r in runs if r["key"])
    pairs = {key: i for i, key in enumerate((k for k, n in counts.items() if n > 1), 1)}
    lines = []
    for i, run in enumerate(runs, 1):
        pair = pairs.get((run["panel"], run["key"]))
        run["pair"] = pair
        label = f"同答组 {pair}" if pair else run["source"]
        run["label"] = f"{i:02} / {run['policy']} · {run['condition']} · {run['split']}"
        metrics = run["metrics"]
        replay, n = metrics["replay"]
        durable = metrics["durable"][0]
        score = "".join(
            f'<span class="score" data-k="{k}"><b>{_pct(x,d)}</b><small>{x} / {d}</small></span>'
            for k, (x, d) in zip(("当次", "持久", "误改", "回归"), metrics.values()))
        lines.append(f'''<button class="line run" type="button" data-index="{i-1}">
<span class="title"><small>{i:02} · {escape(label)} · {escape(run['split'])}</small>
<strong>{escape(run['policy'])}</strong>{escape(run['condition'])}</span>
<span class="chart"><span style="width:{100*durable/n:.4f}%"></span>
<i style="width:{100*(replay-durable)/n:.4f}%"></i></span>{score}</button>''')
    return "".join(lines)


def _finding(runs):
    members = [r for r in runs if r["pair"] == 1]
    if not members:
        return ""
    cards = []
    for r in members[:3]:
        m = r["metrics"]
        cards.append(f'''<div><span>{escape(r["condition"])}</span>
<b>{m["replay"][0]} <em>→</em> {m["durable"][0]}</b></div>''')
    n = members[0]["metrics"]["replay"][1]
    return f'''<div class="finding"><div>同答组 1 · {n} 个持续故障<br>当次通过 → 持久通过</div>
{"".join(cards)}</div>'''


def _audit(audit, runs):
    s = audit["summary"]
    matched = sum(r["panel"] == audit["panel_sha256"] for r in runs)
    state = "通过" if audit["ok"] else "发现异常"
    stats = (("参考解通过", "reference_passed", "episodes"), ("未修复故障被拒", "untreated_rejected", "persistent"),
             ("逐层省略被拒", "omissions_rejected", "coupled_layers"), ("对照误改被拒", "drift_rejected", "controls"),
             ("常量通过当次", "constant_replay_passed", "episodes"), ("常量最终被拒", "constant_rejected", "episodes"))
    values = "".join(f"<div><small>{label}</small><b>{int(s[key])} / {int(s[den])}</b></div>"
                     for label, key, den in stats)
    scope = "加压题" if audit.get("stress") else "基础题"
    note = ("加压审计仅适用于受检版本，不能外推到其他检查集。" if audit.get("stress") else
            "审计只覆盖原始检查，不覆盖加压题新增的检查。")
    return f'''<h2>{scope}审计 · {state}</h2>
<p>种子 {int(audit["seed"])}，执行 {int(s["checks_executed"]):,} 项检查，记录 {len(audit["issues"])} 项异常。
本页 {matched} 次实验使用相同的基础题组。{note}</p>
<div class="audit">{values}</div>
<p>常量程序无论收到什么请求，都会输出当次正确答案。逐层省略只检验参考修复各部分的必要性，其他修复仍有可能通过。</p>'''


def render(audit: dict, experiments: list[dict]) -> str:
    if not experiments:
        raise ValueError("至少需要一份实验结果")
    runs = [_prepare(x) for x in experiments]
    table = _compare(runs)
    # Use a JSON data block and DOM text nodes. No user data becomes JS, CSS or a URL.
    visible = [{k: r[k] for k in ("label", "meta", "cases")} for r in runs]
    data = json.dumps({"runs": visible, "branches": list(VARIANTS.values())},
                      ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    safe_data = data.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    js_hash = b64encode(sha256(_JS.encode()).digest()).decode()
    return _PAGE.format(css=_CSS, table=table, finding=_finding(runs), audit=_audit(audit, runs),
                        total=len(runs), data=safe_data, js=_JS, integrity=js_hash)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--runs", type=Path, nargs="+", required=True)
    args = parser.parse_args()

    def invalid(value):
        raise ValueError(f"非法 JSON 数字 {value}")

    def load(path):
        return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=invalid)

    if args.out.resolve() in {p.resolve() for p in (args.audit, *args.runs)}:
        parser.error("输出与输入文件不能相同")
    try:
        report = render(load(args.audit), [load(p) for p in args.runs])
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8", newline="\n")
    except (KeyError, ValueError, TypeError, OSError) as exc:
        parser.error(str(exc))
    print(f"已生成离线报告，共 {len(args.runs)} 次实验。")


_PAGE = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{integrity}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UpkeepBench · 修复持久性实验</title><style>{css}</style></head>
<body><header><div class="wrap">
<div class="mast"><strong>UpkeepBench <span>/ LAB</span></strong><span>合成开发集　·　{total} 次实验</span></div>
<h1>任务当次通过，<br>重载后还能通过吗？</h1>
<p>先回放出错的任务，再用保存的配置运行新任务、检查既有功能，并让同类事件再次发生。四个阶段都通过，才记作一次持久修复。</p>
{finding}
</div></header>
<main class="wrap">
<section><div class="eyebrow">01　/　实验比较</div>
<h2>当次通过与持久修复</h2>
<p>按输入顺序列出。标有相同「同答组」编号的实验，题组和逐题操作记录一致。点击某行可查看工作流和失败证据。</p>
<div class="legend"><span>持久通过</span><span>仅当次通过</span><span>当次未通过</span></div>
<div class="line headings"><span>实验与设置</span><span>持续故障的结果分布</span><span>当次通过</span><span>持久通过</span><span>误改 ↓</span><span>回归 ↓</span></div>
<div id="runs">{table}</div>
<p class="note">当次和持久以持续故障为分母。误改指瞬态或健康对照中留下了改动。回归指所有情境中至少一项保护任务失败。每一列都给出实际计数与分母。</p>
</section>
<section id="detail"><div class="eyebrow">02　/　工作流与分支</div>
<h2 id="selected">查看单次实验</h2><p id="meta"></p>
<div class="toolbar"><label>实验<select id="experiment"></select></label>
<label>分支<select id="branch"></select></label>
<button id="next" type="button">下一条失败 ↓</button></div>
<div class="legend"><span>通过</span><span>当次通过，最终失败</span><span class="loss">当次或协议失败</span></div>
<div id="matrix" class="scroll"></div>
<p class="note">选择格子可核对该情境。前四列是持续故障，后两列是对照。对照即使输出正确，只要留下改动也判失败。</p>
<article id="evidence"><div class="eyebrow">03　/　逐项核对</div>
<h2 id="caseTitle"></h2><p id="caseMeta"></p><div id="probes"></div></article>
<noscript>请允许此文件运行内嵌脚本以查看分支和证据。上方比较和下方审计无需脚本。</noscript></section>
<section><div class="eyebrow">04　/　判分校验</div>{audit}</section>
<section class="limits"><h2>怎样解读这些数字</h2>
<p>本报告使用合成开发集。助手试跑是同一助手的一次作答，重复判分不会增加独立样本。诊断对照可能使用参考修复。工具脚手架、信息可见性和推理预算各异，不能据此给模型排名。</p>
<p>「仅当次生效」会在回放后丢弃变更。「限改一层」限制最多一个文件与初始内容不同。加压题在保留原题的基础上增加后续检查。这些设置会改变判分条件。</p>
<p>通过只说明在有限的已测输入上符合预期。一次模拟重载无法证明真实环境中的长期可靠性。区间按工作流整体重采样，工作流数量少时只供描述。证据来自实验记录，报告不重新执行代码。</p>
</section></main><footer class="wrap">UpkeepBench　/　离线实验记录</footer>
<script type="application/json" id="payload">{data}</script><script>{js}</script></body></html>'''


_CSS = """
:root{--ink:#122d38;--green:#087967;--teal:#056455;--soft:#ebf5f2;--muted:#526974;--gold:#e8a643;--line:#d8e2e4;--ash:#dde5e8;--bad:#a5382b}
*{box-sizing:border-box}body{margin:0;background:#fafbfa;color:var(--ink);font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
button,select{color:inherit;font:inherit;cursor:pointer}button{border:0;background:transparent}
button:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #1c76b9;outline-offset:2px}
.wrap{width:min(1120px,91%);margin:auto}header{background:#102f3c;color:white;padding:26px 0 46px;border-top:6px solid #27b496}
.mast{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #45606a;padding-bottom:18px;gap:10px;font-size:14px}
.mast strong{font-size:20px}.mast strong span{color:#7be4cd}.mast>span{color:#d8e6ea}
.finding{display:flex;gap:18px;align-items:center;flex-wrap:wrap;margin-top:28px;padding:18px;background:#1c4351;border-radius:7px}
.finding div{flex:1;min-width:126px}.finding span,.finding div:first-child{color:#d4e7e9;font-size:14px}
.finding b{display:block;font-size:28px;line-height:1.3}.finding em{font-style:normal;color:#7be4cd}
h1,h2,h3,p{margin:0}h1{font-size:clamp(30px,4.6vw,54px);line-height:1.23;margin:35px 0 18px;letter-spacing:.02em}
p{max-width:82ch;margin-top:10px;color:var(--muted)}header p{color:#d0e3e7;max-width:68ch}
section{padding:42px 0;border-bottom:1px solid var(--line)}.eyebrow{font-weight:750;color:var(--green);font-size:14px;letter-spacing:.06em;margin-bottom:5px}
h2{font-size:clamp(22px,3vw,29px);line-height:1.4;overflow-wrap:anywhere}.note,small,.legend,footer{font-size:13px;color:var(--muted)}
.note{max-width:none;margin-top:16px}.legend{display:flex;gap:8px 20px;flex-wrap:wrap;margin:20px 0 12px}
.legend span:before{content:"";display:inline-block;width:12px;height:12px;margin-right:7px;vertical-align:-1px;background:var(--green);border-radius:3px}
.legend span:nth-child(2):before,.chart i{background:var(--gold)}.legend span:nth-child(3):before{background:var(--ash)}.legend span.loss:before{background:var(--bad)}
.line{display:grid;align-items:center;width:100%;grid-template-columns:minmax(210px,1.3fr) minmax(130px,1.2fr) repeat(4,minmax(74px,.55fr));gap:14px;padding:15px}
.headings{font-weight:650;font-size:13px;background:#edf1f2;color:var(--muted);padding-block:10px}
.score,.headings span:nth-child(n+3){text-align:right}.run{background:white;text-align:left;border-bottom:1px solid var(--line)}
.run:hover{background:#f2f7f6}.run[aria-pressed=true]{background:var(--soft);box-shadow:inset 4px 0 var(--green)}
.title{font-size:13px;overflow-wrap:anywhere}.title strong{font-size:16px;display:block;line-height:1.4}.title small{display:block;color:var(--green);font-weight:600}
.chart{display:flex;height:12px;border-radius:4px;background:var(--ash);overflow:hidden}.chart span{background:var(--green)}
.score b,.score small,.audit b{display:block;line-height:1.5}.score b{font-size:18px}.score:nth-child(4) b{color:var(--teal)}
.toolbar{display:flex;gap:12px;margin-top:20px;align-items:end}.toolbar label:first-child{flex:1;min-width:0}
.toolbar label{color:var(--muted);font-size:13px}select,#next{display:block;width:100%;border:1px solid #aebfc4;background:white;border-radius:6px;height:44px;padding:0 11px;font-size:15px;color:var(--ink)}
#next{background:var(--teal);color:white;border:none;width:auto}#next:disabled{background:var(--ash);color:var(--muted);cursor:default}
.scroll{overflow:auto;padding:2px}table{width:100%;border-collapse:separate;border-spacing:4px;table-layout:fixed}
th{font-size:14px}th:first-child{text-align:left;width:23%;overflow-wrap:anywhere}thead th{color:var(--muted)}
th:nth-child(6),td:nth-child(6){border-left:2px solid #abbec2;padding-left:7px}
.tile{width:100%;min-height:36px;border-radius:4px;font-size:14px;font-weight:650}
.pass{background:#d2ede6;color:#045c4e}.late{background:#ffe6b9;color:#744000}.fail{background:#f8ddda;color:#902f23}
.tile[aria-pressed=true]{outline:2px solid #163b49;outline-offset:1px}.tile:hover{box-shadow:inset 0 0 0 2px #698b94}.dim{opacity:.4}
article{margin-top:32px;padding:24px;background:white;border:1px solid var(--line);border-radius:8px}
article h2{font-size:23px}#caseMeta{margin-bottom:14px;overflow-wrap:anywhere}details{border-top:1px solid var(--line);padding:10px 0}
summary{cursor:pointer;font-size:14px;overflow-wrap:anywhere}summary b{padding:3px 7px;border-radius:4px;margin-right:10px}
.diff{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:10px}.diff>div{min-width:0}
pre{margin:0;border-radius:5px;background:#f3f6f7;padding:13px;white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.6 ui-monospace,Consolas,monospace}
.audit{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin:20px 0}.audit div{background:#edf3f3;padding:12px}.audit b{font-size:20px}
.limits p{max-width:90ch}.limits h2{font-size:22px}footer{padding:24px 0}
@media(max-width:850px){
 .line{grid-template-columns:repeat(4,1fr);gap:10px}.headings{display:none}.title,.chart{grid-column:1/-1}
 .score{text-align:left}.score:before{content:attr(data-k);font-size:12px;color:var(--muted)}.score b{font-size:16px}
 .audit{grid-template-columns:repeat(3,1fr)}.toolbar{flex-wrap:wrap}.toolbar label:first-child{flex-basis:100%}
 .toolbar label:nth-child(2){flex:1}.mast{flex-wrap:wrap}.mast strong{font-size:17px}
 .tile{font-size:12px;padding:0;min-height:40px}th{font-size:12px}td{padding:0}
 table{border-spacing:3px}th:nth-child(6),td:nth-child(6){padding-left:2px}
 article{padding:15px}.diff{grid-template-columns:1fr}section{padding:30px 0}
}
@media(max-width:510px){.audit{grid-template-columns:repeat(2,1fr)}.mast{font-size:12px}.wrap{width:93%}.legend{gap:5px 10px}.tile{font-size:11px}}
@media(max-width:510px){.finding{gap:14px;padding:14px}.finding div:first-child{font-size:12px}}
@media print{
 @page{margin:12mm}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}body{background:white;font-size:10pt}
 .wrap{width:100%}header{padding:12px 0;background:white;color:var(--ink)}header p,.mast>span,.mast strong span{color:var(--ink)}
 h1{font-size:23pt;margin:14px 0}h2{font-size:16pt}section{padding:15px 0}.toolbar{display:none}
 .finding{color:white;margin-top:8px;gap:8px}.finding b{font-size:15pt}
 .headings,.line{display:grid;grid-template-columns:1.6fr 1fr repeat(4,.6fr);gap:8px;padding:6px}
 .title,.chart{grid-column:auto}.score{text-align:right}.score:before{content:none}.score b,.title strong{font-size:10pt}
 .run,tr,details,.audit{break-inside:avoid}.dim{opacity:1}.scroll{overflow:visible}.tile{min-height:24px}
 .diff{grid-template-columns:1fr 1fr}pre{font-size:8pt}.audit{grid-template-columns:repeat(3,1fr)}
}
"""


_JS = """
"use strict";
const byId = id => document.getElementById(id);
const {runs, branches} = JSON.parse(byId("payload").textContent);
const selector = byId("experiment"), filter = byId("branch"), next = byId("next");
const buttons = Array.from(document.querySelectorAll(".run"));
const nodes = new Map();
let rows = [], active;
function add(parent, tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  parent.append(el);
  return el;
}
function inspect(row, jump) {
  active = row;
  nodes.forEach((btn, c) => {
    btn.setAttribute("aria-pressed", String(c === row));
    btn.classList.toggle("dim", Boolean(filter.value && c.branch !== filter.value));
  });
  byId("caseTitle").textContent = row.title + " · " + row.branch + (row.passed ? " / 通过" : " / 失败");
  const info = [row.family, "种子 " + row.seed, "留存改动 " + (row.edits.join("、") || "无")];
  if (row.drift) info.push("对照出现误改");
  if (row.error) info.push("协议失败 " + row.error);
  byId("caseMeta").textContent = info.join(" · ");
  const target = byId("probes");
  target.replaceChildren();
  for (const check of row.checks) {
    const detail = add(target, "details");
    detail.open = !check.pass;
    const summary = add(detail, "summary");
    add(summary, "b", check.pass ? "通过" : "失败", check.pass ? "pass" : "fail");
    add(summary, "span", check.phase + " / " + check.name);
    const diff = add(detail, "div", undefined, "diff");
    for (const [title, value] of [["实际输出", check.actual], ["期望输出", check.expected]]) {
      const side = add(diff, "div");
      add(side, "small", title);
      add(side, "pre", value);
    }
  }
  next.disabled = !failed().length;
  if (jump) byId("evidence").scrollIntoView({block:"start"});
}
function matches(c) { return !filter.value || c.branch === filter.value; }
function failed() { return rows.filter(c => matches(c) && !c.passed); }
function selectBranch() { inspect(failed()[0] || rows.find(matches), false); }
function selectRun(index) {
  selector.value = String(index);
  const run = runs[index];
  buttons.forEach((btn, i) => btn.setAttribute("aria-pressed", String(i === index)));
  byId("selected").textContent = run.label;
  byId("meta").textContent = run.meta;
  rows = run.cases;
  nodes.clear();
  const matrix = byId("matrix");
  matrix.replaceChildren();
  const table = add(matrix, "table");
  const header = add(add(table, "thead"), "tr");
  for (const name of ["工作流", ...branches]) add(header, "th", name).scope = "col";
  const body = add(table, "tbody");
  const multi = new Set(rows.map(r => r.seed)).size > 1;
  let tr;
  for (const c of rows) {
    if (c.branch === branches[0]) {
      tr = add(body, "tr");
      add(tr, "th", c.title + (multi ? " / " + c.seed : "")).scope = "row";
    }
    const cls = c.passed ? "pass" : c.replay ? "late" : "fail";
    const name = c.passed ? "通过" : c.drift ? "误改" : c.replay ? "失效" : "失败";
    const tile = add(add(tr, "td"), "button", name, "tile " + cls);
    tile.type = "button";
    tile.setAttribute("aria-label", [c.title,c.seed,c.branch,name].join(" "));
    tile.onclick = () => {
      if (!matches(c)) filter.value = "";
      inspect(c, true);
    };
    nodes.set(c, tile);
  }
  selectBranch();
}
runs.forEach((r, i) => { add(selector, "option", r.label).value = String(i); });
add(filter, "option", "全部分支").value = "";
branches.forEach(b => { add(filter, "option", b).value = b; });
buttons.forEach((btn, i) => {
  btn.onclick = () => { selectRun(i); byId("detail").scrollIntoView({block:"start"}); };
});
selector.onchange = () => selectRun(Number(selector.value));
filter.onchange = selectBranch;
next.onclick = () => {
  const list = failed();
  if (list.length) inspect(list[(list.indexOf(active) + 1) % list.length], true);
};
selectRun(0);
"""


if __name__ == "__main__":
    main()
