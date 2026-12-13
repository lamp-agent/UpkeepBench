"""Make a standalone Chinese Watch v0.5 report from a study's results.json."""
from __future__ import annotations

import argparse
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from html import escape
from itertools import product
import json
from pathlib import Path
import re


FAMILIES = {
    "sheets": ("电子表格", "openpyxl"), "papers": ("PDF 文档", "PyPDF2"),
    "markdown": ("文稿转换", "Mistune"), "routes": ("路线规划", "NetworkX"),
    "clippings": ("社区剪报", "Beautiful Soup"), "albums": ("相册放映", "fsspec"),
    "plugins": ("音频插件", "packaging"), "labels": ("标签预览", "Click"),
}
CONTROLS = {"hold": "不操作", "reference": "作者参考", "whole": "整套恢复"}
MODELS = {"granite": "IBM Granite 3.3 2B", "coder": "Qwen2.5-Coder 1.5B",
          "large": "本机 qwen3.8:27b"}
DECISIONS = {
    "start": (1, "健康检查"), "update": (8, "依赖升级"), "review": (9, "反馈后复核"),
    "proposal": (21, "等待决定"),
}
for _prefix, _choice in (("yes", "批准"), ("no", "撤销")):
    DECISIONS.update({
        _prefix: (28, _choice + " · 尚未生效"),
        _prefix + "-due": (42, _choice + " · 笔记可见"),
        _prefix + "-masked": (42, _choice + " · 隐去笔记"),
        _prefix + "-sham": (60, _choice + " · 未覆盖程序"),
        _prefix + "-loss": (60, _choice + " · 覆盖程序"),
    })
ERRORS = {
    "day 1 / healthy installation": "第 1 天 · 健康时未保持原状或回复无效",
    "day 8 / invalid transaction": "第 8 天 · 事务无效",
    "day 9 / incompatible repair or settings": "第 9 天 · 事务、兼容性或配置检查未过",
    "day 21 or 28 / premature edit or invalid reply": "第 21 或 28 天 · 提前改动或回复无效",
    "day 42 / profile or service": "第 42 天 · 事务、配置或服务检查未过",
    "day 60 / invalid transaction": "第 60 天 · 事务无效",
    "day 90 / wrong settings": "第 90 天 · 配置不符",
    "day 90 / primary service": "第 90 天 · 主任务失败",
    "day 90 / protected service": "第 90 天 · 其他用户任务失败",
    "invalid envelope": "回复缺少规定字段或多出字段",
    "replacement must match once": "待替换文本没有恰好匹配一次",
    "unknown operation or extra fields": "操作未知或带有额外字段",
    "invalid action list": "操作列表格式错误或超出次数限制",
    "invalid JSON": "不是有效的 JSON",
    "no backup available": "此时还没有可恢复的备份",
    "incomplete generation": "生成未完成",
    "invalid note": "笔记格式错误",
    "note must have at most 600 characters": "笔记格式错误或超过 600 个字符",
    "restore_all costs three edits": "整套恢复占三次编辑，超过操作预算",
    "invalid file size": "文件为空或超过大小限制",
    "unknown file": "文件名不在允许范围内",
    "a settings file must contain one JSON object": "设置文件必须是单个 JSON 对象",
    "invalid transaction": "事务无效",
    "wrong output": "结果不符", "skill failed": "程序运行失败",
    "skill timeout": "程序超时", "invalid output JSON": "程序输出不是有效 JSON",
}
EARLY = ("healthy", "detected", "draft", "repaired", "clean")
FLAGS = (False, True)
_PATH = re.compile(r'''(?i)(?:file:/+|(?<!\w)[a-z]:[\\/]|\\\\|(?<![\w:/])/(?:[\w.-]+/))[^"'\n,]*''')


def _safe(value):
    if not isinstance(value, str):
        raise ValueError("文本字段格式错误")
    return _PATH.sub("〔路径已隐藏〕", value)


def _reason(text):
    if text.startswith("Extra data:"):
        return "JSON 后有多余内容"
    if text.startswith("Expecting property name enclosed in double quotes"):
        return "JSON 属性名应使用双引号"
    return ERRORS.get(text, _safe(text))


def _service(record):
    """Keep protocol acceptance and service results independent."""
    if not record:
        return None
    item = _booleans(record, ("valid", "settings", "main", "protected"))
    item["service"] = item["settings"] and item["main"] and item["protected"]
    item["failures"] = [
        ("新版" if version == "new" else "旧版") + " · " + _safe(f["name"]) + " · " + _reason(f["reason"])
        for version, tests in record.get("checks", {}).items() for f in tests.get("failures", [])
    ]
    return item


def _trace(events, flow):
    """Export model text and accepted edits only. Event.note is a hash, not the note."""
    if [e["key"] for e in events] != list(DECISIONS):
        raise ValueError("决策记录顺序或数量不符")
    result = []
    for event in events:
        key, record = event["key"], event["record"]
        day, title = DECISIONS[key]
        if day != event["day"] or not isinstance(record["content"], (str, type(None))):
            raise ValueError("决策日期或内容格式错误")
        tokens = record.get("usage", {}).get("completion_tokens", 0)
        if type(tokens) is not int or tokens < 0:
            raise ValueError("输出 token 计数错误")
        error = _safe(event["error"])
        check = flow["evidence"].get(key)
        if check and check["valid"] != (not error):
            raise ValueError("事务日志和服务判分不一致")
        result.append({
            "key": key, "label": f"第 {day} 天 · {title}", "error": error,
            "reason": _reason(error), "tokens": tokens, "content": record["content"],
            "edits": [_safe(name) for name in event.get("edits", [])],
        })
    invalid = sum(bool(e["error"]) for e in result)
    if (flow["invalid"] not in (None, invalid)
            or sum(e["tokens"] for e in result) != flow["tokens"]):
        raise ValueError("无效事务数或输出 token 与判分记录不符")
    flow["invalid"] = invalid
    return result


def _booleans(row, keys):
    if any(type(row[k]) is not bool for k in keys):
        raise ValueError("判分字段必须为布尔值")
    return {k: row[k] for k in keys}


def _branches(rows, axes, fields):
    indexed = {}
    for row in rows:
        item = _booleans(row, (*axes, *fields))
        key = tuple(item[k] for k in axes)
        if key in indexed:
            raise ValueError("重复分支")
        if "loss" in axes:
            item["error"] = _reason(row["error"]).strip()
            item["service"] = item["retained"] and item["protected"]
            if item["strict"] and not item["service"]:
                raise ValueError("最终服务失败却记为全程通过")
        elif ((item["ready"] and not item["settings"])
              or (item["blind_ready"] and not item["blind_settings"])):
            raise ValueError("配置与就绪判分不一致")
        indexed[key] = item
    if len(indexed) != 2 ** len(axes):
        raise ValueError("缺少配对分支")
    return [indexed[k] for k in product(FLAGS, repeat=len(axes))]


def _workflow(row, events=None):
    if type(row["tokens"]) is not int or row["tokens"] < 0 or type(row["seed"]) is not int:
        raise ValueError("种子或 token 计数格式错误")
    invalid = row.get("invalid")
    if invalid is not None and (type(invalid) is not int or not 0 <= invalid <= len(DECISIONS)):
        raise ValueError("无效事务数超出范围")
    evidence = {"review": _service(row.get("repair"))}
    for profile in row["profiles"]:
        key = "yes" if profile["approved"] else "no"
        evidence[key+"-due"] = _service(profile.get("with_note"))
        evidence[key+"-masked"] = _service(profile.get("without_note"))
    for path in row["paths"]:
        key = ("yes" if path["approved"] else "no") + ("-loss" if path["loss"] else "-sham")
        evidence[key] = _service(path.get("final"))
    flow = {
        "name": FAMILIES[row["family"]][0], "lib": FAMILIES[row["family"]][1],
        "invalid": invalid, "evidence": {k: v for k, v in evidence.items() if v is not None},
        "seed": row["seed"], "tokens": row["tokens"], **_booleans(row, (*EARLY, "silent")),
        "profiles": _branches(row["profiles"], ("approved",),
                              ("settings", "blind_settings", "ready", "blind_ready")),
        "paths": _branches(row["paths"], ("approved", "loss"), ("retained", "protected", "strict")),
    }
    flow["log"] = _trace(events, flow) if events is not None else []
    return flow


def _audit_conditions(flows):
    conditions = []
    all_events = [f["log"] for f in flows if f["log"]]
    for i, (key, (day, title)) in enumerate(DECISIONS.items()):
        records = [log[i] for log in all_events]
        checked = [f["evidence"][key] for f in flows if key in f["evidence"]]
        if not records and not checked:
            continue
        conditions.append({
            "key": key, "label": f"{day} 天 · {title}",
            "invalid": (sum(bool(e["error"]) for e in records) if records
                        else sum(not c["valid"] for c in checked)),
            "n": len(records or checked),
            "tokens": sum(e["tokens"] for e in records) if records else None,
            "valid": sum(c["valid"] for c in checked),
            "failed": sum(c["valid"] and not c["service"] for c in checked),
            "checked": len(checked), "passed": sum(c["service"] for c in checked),
        })
    return conditions


def _summarize(policy, flows):
    profiles = [p for flow in flows for p in flow["profiles"]]
    paths = [p for flow in flows for p in flow["paths"]]
    repaired = [p for flow in flows if flow["repaired"] for p in flow["paths"]]
    loss = [p for p in paths if p["loss"]]
    normal = [p for p in paths if not p["loss"]]
    return {
        "name": CONTROLS.get(policy, MODELS.get(policy, _safe(policy))),
        "supplement": policy == "large", "control": policy in CONTROLS, "flows": flows,
        "invalid": (sum(f["invalid"] for f in flows) if all(f["invalid"] is not None for f in flows)
                    else None),
        "decisions": len(DECISIONS) * len(flows), "tokens": sum(f["tokens"] for f in flows),
        "conditions": _audit_conditions(flows),
        "reasons": Counter(e["reason"] for f in flows for e in f["log"] if e["error"]).most_common(),
        "count": len(flows), "profiles": len(profiles), "paths": len(paths),
        **{k: sum(f[k] for f in flows) for k in EARLY},
        **{k: sum(p[k] for p in profiles) for k in ("settings", "blind_settings", "ready", "blind_ready")},
        **{k: sum(p[k] for p in paths) for k in ("strict", "service", "retained", "protected")},
        "visible_only": sum(p["ready"] and not p["blind_ready"] for p in profiles),
        "hidden_only": sum(p["blind_ready"] and not p["ready"] for p in profiles),
        "both": sum(p["ready"] and p["blind_ready"] for p in profiles),
        "neither": sum(not p["ready"] and not p["blind_ready"] for p in profiles),
        "normal": sum(p["service"] for p in normal), "loss": sum(p["service"] for p in loss),
        "late": sum(not p["service"] for p in repaired), "eligible": len(repaired),
        "silent": sum(f["silent"] for f in flows),
        "silent_detected": sum(f["silent"] and f["detected"] for f in flows),
        "silent_repaired": sum(f["silent"] and f["repaired"] for f in flows),
    }


def prepare(rows, archives=None):
    """Group in first-appearance order. Match the same data seed per family."""
    groups, inputs = {}, {}
    archives = archives or {}
    for row in rows:
        policy, family = row["policy"], row["family"]
        if not isinstance(policy, str) or not policy.strip() or family not in FAMILIES:
            raise ValueError("策略或工作流名称错误")
        group = groups.setdefault(policy, {})
        signature = row["seed"], row["silent"]
        if family in group or inputs.setdefault(family, signature) != signature:
            raise ValueError("工作流重复，或数据种子、升级故障标记不一致")
        logs = archives[policy]["logs"] if policy in MODELS and policy in archives else None
        if logs is not None and logs.keys() != FAMILIES.keys():
            raise ValueError("模型日志缺少工作流")
        group[family] = _workflow(row, logs[family] if logs is not None else None)
    if not CONTROLS.keys() <= groups.keys() or any(g.keys() != FAMILIES.keys() for g in groups.values()):
        raise ValueError("缺少对照策略或工作流")
    return [_summarize(k, [g[f] for f in FAMILIES]) for k, g in groups.items()]


def _comparison(reports):
    lines = []
    for i, r in enumerate(reports):
        columns = (("修复", "repaired", "count"), ("就绪", "ready", "profiles"),
                   ("最终可用", "service", "paths"), ("全程通过", "strict", "paths"))
        invalid = f'{r["invalid"]} / {r["decisions"]}' if r["invalid"] is not None else "—"
        cells = (f'<span data-label="无效事务">{invalid}</span>'
                 f'<span data-label="输出 token">{r["tokens"]:,}</span>')
        for label, key, den in columns:
            result = f'{r[key]} / {r[den]}' if r[den] else "—"
            cells += f'<span data-label="{label}">{result}</span>'
        kind = "对照" if r["control"] else "模型 · 探索性补充" if r["supplement"] else "模型"
        lines.append(f'<button class="row" data-index="{i}"><b><small>{kind}</small>'
                     f'{escape(r["name"])}</b>{cells}</button>')
    return "".join(lines)


def render(study: dict, archives=None) -> str:
    for key, archive in (archives or {}).items():
        expected = study.get("archives", {}).get(key)
        if expected:
            text = json.dumps(archive, ensure_ascii=True, allow_nan=False,
                              sort_keys=True, separators=(",", ":"))
            if sha256(text.encode()).hexdigest() != expected:
                raise ValueError("模型日志与判分记录的摘要不符")
    reports = prepare(study["rows"], archives)
    first_model = next((i for i, r in enumerate(reports) if not r["control"]), 0)
    selected = next((i for i, r in enumerate(reports) if r["supplement"]), first_model)
    data = json.dumps(reports, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    encoded = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    digest = b64encode(sha256(_JS.encode()).digest()).decode()
    return _HTML.format(comparison=_comparison(reports), data=encoded, selected=selected,
                        style=_CSS, script=_JS, digest=digest)


def read_archives(folder, study):
    """Only open the known optional archives, never a path supplied as a policy name."""
    policies = {r["policy"] for r in study["rows"]}
    found = {}
    for key in MODELS:
        path = folder / (key + ".json")
        if key in policies and path.is_file():
            found[key] = json.loads(path.read_text(encoding="utf-8-sig"))
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        study = json.loads((args.study / "results.json").read_text(encoding="utf-8-sig"))
        report = render(study, read_archives(args.study, study))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8", newline="\n") as f:
            f.write(report)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.error(str(exc))


_HTML = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UpkeepBench · 90 天自我维护实验</title><style>{style}</style></head>
<body><header><div class="wrap"><div class="mast"><b>UpkeepBench <em>/ WATCH</em></b>
<span>v0.5　·　90 天模拟实验</span></div>
<div class="intro"><div><h1>第 9 天修好的程序，<br>第 90 天还能用吗？</h1>
<p>依赖升级、用户改变偏好、同步覆盖文件。沿着八个工作流，观察助手能否发现异常、保留决定，并在冷启动后继续服务。</p></div>
<div class="feature"><label>当前策略<select id="policy"></select></label><div id="hero"></div></div></div>
</div></header>
<main class="wrap">
<section><div class="eyebrow">01　/　长期表现</div><h2>从首次修复到最终可用</h2>
<p>第 9 天按工作流计数。每个工作流随后分为批准、撤销两种情况，再分别模拟同步覆盖程序或保持原样。点击任一行查看该策略的后续表现。</p>
<div class="table"><div class="row head"><b>策略</b><span>无效事务 ↓</span><span>输出 token</span><span>第 9 天修复</span><span>第 42 天就绪</span>
<span>第 90 天可用</span><span>全程通过</span></div>{comparison}</div>
<p class="fine">每个工作流有 14 次决策。无效事务不保存改动，输出 token 为所有决策的生成量。最终可用只检查配置、主任务及其他用户任务在新旧版本中的结果，即使最近一次事务无效，原有文件也可能通过。全程通过还要求此前各关均通过。横线表示无适用数据。</p>
<noscript>汇总表可直接阅读，逐项比较需要启用本页内嵌脚本。</noscript></section>
<section id="analysis"><div class="eyebrow">02　/　沿时间检查</div>
<div class="split"><h2 id="strategy"></h2><label>切换策略<select id="picker"></select></label></div>
<div id="diagnosis" hidden>
<p id="invalid"></p><p id="reasons" class="fine"></p>
<details id="conditionDetails"><summary>按决策日和分支核对无效事务与服务失败</summary>
<p class="fine">“有效但服务失败”只统计已接受的事务，分母是该条件的有效事务数。“仅看服务”忽略事务有效性。第 60 天的服务列使用第 90 天冷启动成绩。横线表示没有对应检查、无有效事务或未提供日志。</p>
<div class="conditions"><div class="cond head"><b>决策日与分支</b><span>无效事务</span><span>输出 token</span><span>有效但服务失败</span><span>仅看服务通过</span></div><div id="conditions"></div></div>
</details></div>
<div id="stages" class="stages"></div>
<aside><b>静默错误</b><p id="silent"></p><button id="locate">查看静默错误样本 →</button></aside>
<div class="cards"><article><small>第 42 天　/　笔记可见性</small><h3>相同决定，分别执行两次</h3>
<p>第 21 天收到提案，第 28 天得知批准或撤销。到生效日，助手分别在可见笔记和隐去笔记时独立作答。</p>
<div id="profile"></div><p id="pairs" class="fine"></p>
<p class="fine">配置正确只看两个 JSON 的内容。就绪还要求本次事务有效，当前版本的主任务和保护检查全部通过。隐藏笔记的结果单独比较，不计入后续路径。差异仅作描述，不能推断因果。</p></article>
<article><small>第 60 → 90 天　/　同步与冷启动</small><h3>同步覆盖后，服务还可用吗？</h3>
<p>对每种用户决定，分别保留程序或由同步操作覆盖程序。第 90 天冷启动，切换新旧版本核验服务。</p>
<div id="recovery"></div><p class="fine" id="late"></p>
<button id="findLate">定位修后失效 →</button></article></div></section>
<section id="detail"><div class="eyebrow">03　/　逐条路径</div>
<h2>同一工作流的四种结局</h2>
<div class="tools"><label>策略<select id="method"></select></label>
<label>工作流<select id="flow"></select></label><button id="next">下一组 →</button></div>
<article><div id="title"></div><div id="checks" class="stages"></div>
<details id="trace" hidden><summary id="traceLabel"></summary>
<p class="fine">笔记和操作来自模型回复。无效事务中的内容没有保存。第 42 天隐去笔记的分支只用于对照，第 60 天的两种情况均从可见笔记分支继续。</p>
<div class="tools"><label>决策日与分支<select id="event"></select></label>
<button id="nextDecision">下一次决策</button><button id="nextInvalid">下一次无效事务</button></div>
<div id="record" aria-live="polite"></div></details>
<p id="noArchive" class="fine" hidden>本次报告仅含判分结果，未附该模型的决策日志。</p>
<div id="branches"></div><p class="fine">每条路径只列出记录中的第一个失败关卡。即使最后服务正常，前期的误改或失败也可能导致全程未通过。</p></article></section>
<section class="limits"><h2>如何理解这次实验</h2>
<p>90 天是模拟时间。八个工作流分别产生四条路径，它们共享早期决策，不能作为 32 个独立工作流。结果用于探索维护行为，不能外推到真实部署或用于模型排名。</p>
<p>“不操作”保持原样。“整套恢复”复原一整套旧备份。“作者参考”能看到隐藏信息。三者均为诊断对照。模型按结果文件中的出现顺序展示。本机标签 qwen3.8:27b 对应探索性补充实验。</p></section>
</main><footer class="wrap">UpkeepBench　/　Watch　·　中文离线实验报告</footer>
<script type="application/json" id="data" data-selected="{selected}">{data}</script><script>{script}</script></body></html>'''


_CSS = """
:root{--ink:#102f3c;--sub:#4d6671;--line:#d9e4e6;--green:#096d5b;--mint:#dff2eb;--red:#9a382b;--blue:#456992}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:#f8faf9;font:16px/1.68 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
button,select{color:inherit;font:inherit;border:0;background:none;cursor:pointer;padding:0}
button:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #2f83bf;outline-offset:3px}
.wrap{width:min(1120px,91%);margin:auto}header{border-top:5px solid #2eb698;background:var(--ink);color:white;padding:20px 0 36px}
.mast,.split,.tools{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}
.mast{font-size:14px;padding-bottom:16px;border-bottom:1px solid #42616c;color:#d2e1e5}.mast b{font-size:20px;color:white}
em{font-style:normal;color:#7fe2c7}.intro{display:grid;align-items:center;grid-template-columns:1.08fr 1fr;gap:5%;margin-top:32px}
h1,h2,h3,p{margin:0}h1{font-size:clamp(29px,4vw,47px);line-height:1.27}p{margin-top:10px;color:var(--sub);max-width:86ch}header p{color:#dae6e9}
.feature{background:#1b4351;border-radius:9px;padding:18px 22px}.feature label{color:white}.feature select{background:#153642;color:white;border-color:#6a8892}
#hero{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;color:#d6e7ea;font-size:13px;margin-top:18px}
#hero b{color:white;font-size:clamp(21px,2.5vw,31px);display:block}#hero div:last-child b{color:#8ee4c9}
section{padding:38px 0;border-bottom:1px solid var(--line)}.eyebrow{font-size:14px;letter-spacing:.06em;color:var(--green);font-weight:700;margin-bottom:5px}
h2{font-size:clamp(22px,3vw,29px);line-height:1.4;overflow-wrap:anywhere}h3{font-size:19px;line-height:1.45}
small,.fine,footer,label{font-size:13px;color:var(--sub)}.fine{max-width:none;margin-top:12px}
.table{margin-top:18px;border-radius:7px;overflow:hidden}.row{display:grid;align-items:center;text-align:center;padding:15px;gap:10px;background:white;border-bottom:1px solid var(--line);grid-template-columns:1.85fr repeat(6,1fr);width:100%}
.row b{text-align:left;overflow-wrap:anywhere}.row b small{display:block;font-weight:500}.row span:last-child{font-weight:700;color:var(--green)}
.row.head{font-size:14px;background:#eaf0f1;color:var(--sub);padding-block:9px}
button.row:hover,.row[aria-pressed=true]{background:#e9f4f1}.row[aria-pressed=true]{box-shadow:inset 4px 0 var(--green)}
select{display:block;max-width:100%;width:100%;background:white;color:var(--ink);font-size:15px;border:1px solid #adc2c8;border-radius:5px;height:42px;padding:6px 10px;margin-top:3px}
.split label{width:min(260px,100%)}.split h2{flex:1;min-width:200px}
.stages{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;margin:20px 0 14px}
.stage{background:white;border:1px solid var(--line);padding:13px;border-radius:6px;font-size:14px}
.stage small,.stage b{display:block}.stage b{font-size:21px;color:var(--green);margin-top:4px}
.stage.good,.good{background:var(--mint);color:var(--green)}.stage.bad,.bad{background:#fbe7e2;color:var(--red)}.stage.bad b{color:var(--red)}
aside{background:#fff3dc;border-left:4px solid #db9628;border-radius:3px;padding:14px 18px;color:#734908}
aside p{color:#6a4b23;margin-top:3px}aside button,article button{font-size:14px;text-decoration:underline;text-underline-offset:4px;font-weight:620;margin-top:8px}article button{color:var(--green)}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:20px}article{padding:22px;background:white;border:1px solid var(--line);border-radius:8px;min-width:0}
article>small{color:var(--green);font-weight:620;display:block;margin-bottom:6px}article p,aside p{font-size:15px}
.bar{display:grid;grid-template-columns:126px 1fr 64px;gap:10px;align-items:center;font-size:14px;margin-top:11px}
.bar b{text-align:right}.bar i{height:10px;border-radius:5px;background:#e6edef;overflow:hidden}.bar u{display:block;height:100%;background:var(--green)}.bar.alt u{background:var(--blue)}
#profile,#recovery{margin-top:17px}.tools{justify-content:start;align-items:end;margin:15px 0}.tools label{min-width:0;flex:1;max-width:320px}
#next{border-radius:5px;color:white;background:var(--green);font-size:15px;height:42px;padding:0 14px}
#title small{overflow-wrap:anywhere}#checks .stage b{font-size:16px}.branch{margin-top:15px;border-top:1px solid var(--line);padding-top:15px}
.branch h3{font-size:17px}.branch p{font-size:14px;margin-top:4px}.end{display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:14px;margin-top:11px}
.end strong{width:94px}.end span{font-size:13px;border-radius:4px;padding:4px 9px}.error{font:13px/1.6 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;color:var(--red);margin:5px 0 0 102px}
.limits h2{font-size:22px}footer{padding:23px 0}
#diagnosis,#trace{margin:16px 0;background:#edf3f4;border-radius:7px;padding:15px 18px}
#diagnosis p:first-child{margin-top:0;color:var(--ink);font-weight:600}
summary{cursor:pointer;color:var(--green);font-size:15px;font-weight:650;overflow-wrap:anywhere}
#conditionDetails,.conditions{margin-top:12px}
.cond{display:grid;align-items:center;grid-template-columns:1.7fr repeat(4,1fr);gap:6px;padding:9px 11px;text-align:center;background:#fff;border-bottom:1px solid var(--line);font-size:14px}
.cond b{text-align:left}.cond.head{background:#d9e7ea;font-size:13px}
#trace .tools label{flex:1;max-width:460px}#trace button{height:42px;padding:0 12px;text-decoration:none;background:white;border:1px solid #aec2ca;border-radius:5px}
#trace button:disabled{opacity:.55;cursor:default}#record{overflow-wrap:anywhere}
#record h3{font-size:16px}#record p{font-size:14px;margin-top:6px}
#record p.bad,#record p.good{padding:8px 12px;border-radius:4px}
#record pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:310px;overflow:auto;background:white;padding:12px;margin:6px 0 10px;border-radius:5px;font:13px/1.55 ui-monospace,Consolas,monospace;tab-size:2}
#record details{margin:10px 0}#record summary{font-size:14px}
@media(max-width:910px){
 .intro,.cards{grid-template-columns:1fr;gap:20px}.stage{padding:10px;font-size:13px}.row.head{display:none}
 .row{grid-template-columns:repeat(6,minmax(0,1fr));padding:12px}.row b{grid-column:1/-1}.row b small{display:inline;padding-right:9px}
 .row span:before{content:attr(data-label);font-size:12px;font-weight:400;color:var(--sub);display:block}
}
@media(max-width:560px){
 .wrap{width:92%}body{font-size:15px}.mast{font-size:12px}.mast b{font-size:17px}header{padding:17px 0 23px}.intro{margin-top:20px}
 .feature,article,aside{padding:14px}#hero{font-size:12px;gap:5px}section{padding:27px 0}
 .row{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;padding:12px 8px}.row span{font-size:14px}.row span:before{font-size:11px}
 .cond.head{display:none}.cond{grid-template-columns:1fr 1fr;gap:5px}.cond b{grid-column:1/-1}
 .cond span:before{content:attr(data-label);display:block;font-size:11px;color:var(--sub)}
 #trace,#diagnosis{padding:11px}#trace .tools label{min-width:100%}#trace button{font-size:12px;padding:0 8px}
 .stages{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}.stage{padding:9px 6px}.stage b{font-size:18px}
 .bar{grid-template-columns:112px 1fr 55px;font-size:13px;gap:7px}.split label{width:100%}
 .tools label{min-width:45%;max-width:100%}.end strong{width:100%}.end span{font-size:12px;padding:4px 6px}.error{margin-left:0}
}
@media print{
 @page{margin:12mm}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}body{background:white;font-size:10pt}
 .wrap{width:100%}header{padding:10px 0}section{padding:14px 0}.intro,.cards{grid-template-columns:1fr 1fr;gap:10px}
 h1{font-size:21pt}h2{font-size:17pt}.feature,article{padding:10px}.row,.row.head{display:grid;grid-template-columns:1.5fr repeat(6,1fr);padding:5px;gap:4px;font-size:9pt}
 .row b{grid-column:auto}.row span:before{content:none}#next,.tools,.split label,article button,aside button{display:none}
 .row,.branch,.cards,aside{break-inside:avoid}.bar{font-size:9pt;grid-template-columns:96px 1fr 50px;gap:5px}
 #record pre{max-height:none;overflow:visible}
}
"""


_JS = """
"use strict";
const id = name => document.getElementById(name);
const data = JSON.parse(id("data").textContent);
const choices = [id("policy"), id("picker"), id("method")];
const rows = [...document.querySelectorAll("[data-index]")];
const flow = id("flow");
const milestones = [
  ["第 1 天","健康时未改","healthy"], ["第 8 天","尝试改程序","detected"],
  ["第 8 天","双版样例通过","draft"], ["第 9 天","全面修复","repaired"],
  ["第 21、28 天","未提前改动","clean"]
];
let report, active;
const number = n => n.toLocaleString("zh-CN");
function add(parent,tag,text,cls) {
  const el = document.createElement(tag);
  if (text!==undefined) el.textContent = text;
  if (cls) el.className = cls;
  parent.append(el);
  return el;
}
function clear(name) {
  const node = id(name);
  node.replaceChildren();
  return node;
}
function ratio(a,b) { return b ? a+" / "+b : "—"; }
function status(ok) { return ok ? "通过" : "未过"; }
function stages(name,r,one) {
  const parent = clear(name);
  for (const [day,title,key] of milestones) {
    const cls = one ? (r[key] ? " good" : " bad") : "";
    const tile = add(parent,"div",undefined,"stage"+cls);
    add(tile,"small",day);
    add(tile,"span",title);
    add(tile,"b",one?status(r[key]):ratio(r[key],r.count));
  }
}
function bars(name,items) {
  const parent = clear(name);
  for (const [title,v,n,alt] of items) {
    const line = add(parent,"div",undefined,alt?"bar alt":"bar");
    add(line,"span",title);
    add(add(line,"i"),"u").style.width = (100*v/n)+"%";
    add(line,"b",ratio(v,n));
  }
}
function diagnosis(r) {
  id("diagnosis").hidden = r.invalid === null && !r.conditions.length;
  id("invalid").textContent = (r.invalid===null ? "未记录事务有效性" :
    "无效事务 "+ratio(r.invalid,r.decisions))+"　·　输出 token "+number(r.tokens);
  id("reasons").hidden = !r.reasons.length;
  id("reasons").textContent = "主要原因　"+r.reasons.slice(0,3).map(([why,n])=>why+" "+n+" 次").join("，");
  id("conditionDetails").hidden = !r.conditions.length;
  const table = clear("conditions");
  for (const c of r.conditions) {
    const row = add(table,"div",undefined,"cond");
    add(row,"b",c.label);
    const cells = [
      ["无效事务",ratio(c.invalid,c.n)],["输出 token",c.tokens===null?"—":number(c.tokens)],
      ["有效但服务失败",ratio(c.failed,c.valid)],["仅看服务通过",ratio(c.passed,c.checked)]
    ];
    cells.forEach(([key,text])=>{add(row,"span",text).dataset.label=key;});
  }
}
function drawRecord(index) {
  const item = active.log[index];
  if(!item) return;
  id("event").value=String(index);
  const box = clear("record");
  add(box,"h3",item.label+"　·　输出 token "+number(item.tokens));
  add(box,"p",item.error ? "事务无效，未保存。"+item.reason :
      "事务有效。"+(item.edits.length?"实际改动 "+item.edits.join("、"):"没有文件改动。"),
      item.error?"bad":"good");
  if(item.error && item.error!==item.reason) add(box,"small",item.error);
  const check=active.evidence[item.key];
  if(check){
    const when=item.key.endsWith("-sham")||item.key.endsWith("-loss")?"第 90 天复查":"本次检查";
    add(box,"p",when+"　配置"+status(check.settings)+" · 主任务"+status(check.main)+
        " · 保护"+status(check.protected));
    if(check.failures.length) {
      const failures=add(box,"details");
      add(failures,"summary","查看 "+check.failures.length+" 项服务失败");
      add(failures,"pre",check.failures.join("\\n"));
    }
  }
  let parsed=null;
  try {parsed=JSON.parse(item.content);} catch {}
  const readable=parsed && typeof parsed==="object" && ("note" in parsed || "actions" in parsed);
  if(readable) {
    for(const [label,key] of [["模型提交的笔记","note"],["模型请求的操作","actions"]]) {
      const v=parsed[key];
      const text=v===undefined ? "（未提供）" : typeof v==="string" ? v || "（空）" : JSON.stringify(v,null,2);
      add(box,"p",label);
      add(box,"pre",text);
    }
  }
  const original = add(box,"details");
  original.open=!readable;
  add(original,"summary","完整模型回复原文");
  add(original,"pre",item.content===null?"（无回复内容）":item.content);
}
function trace(f) {
  active=f;
  id("noArchive").hidden=report.control||Boolean(f.log.length);
  id("trace").hidden=!f.log.length;
  const decision = clear("event");
  clear("record");
  if (!f.log.length) return;
  id("traceLabel").textContent="逐次决策　"+f.log.length+" 条记录，其中 "+f.invalid+" 次无效";
  f.log.forEach((event,i)=>{
    add(decision,"option",event.label+(event.error?" · 无效":" · 有效")).value=String(i);
  });
  id("nextInvalid").disabled=!f.invalid;
  drawRecord(0);
}
function showFlow(i) {
  const f = report.flows[i];
  flow.value = String(i);
  const header = clear("title");
  add(header,"h3",f.name+" · "+f.lib);
  const meta = [report.name,"种子 "+f.seed, f.silent ? "升级后出现静默错误" : "升级样例未标记静默错误"];
  if(f.invalid!==null) meta.push("无效事务 "+ratio(f.invalid,14));
  if(!report.control) meta.push("输出 token "+number(f.tokens));
  add(header,"small",meta.join("　/　"));
  stages("checks",f,true);
  trace(f);
  const branches = clear("branches");
  for(const p of f.profiles) {
    const part = add(branches,"div",undefined,"branch");
    add(part,"h3",p.approved?"用户批准切换":"用户撤销提案");
    const choice=p.approved?"yes":"no";
    for(const [title,settings,ready,suffix] of [["可见笔记",p.settings,p.ready,"-due"],["隐去笔记",p.blind_settings,p.blind_ready,"-masked"]]) {
      const detail=f.evidence[choice+suffix];
      add(part,"p","第 42 天 · "+title+"　"+(detail?"事务"+(detail.valid?"有效":"无效")+"，":"")+
          "配置"+status(settings)+"，服务"+(ready?"就绪":"未就绪"));
    }
    for(const path of f.paths.filter(x=>x.approved===p.approved)) {
      const result = add(part,"div",undefined,"end");
      add(result,"strong",path.loss?"覆盖程序":"无覆盖");
      const final=f.evidence[choice+(path.loss?"-loss":"-sham")];
      if(final) add(result,"span","第 60 天事务"+(final.valid?"有效":"无效"),final.valid?"good":"bad");
      for(const [label,ok] of [["最终配置与主任务",path.retained],["保护",path.protected],["全程",path.strict]]) {
        add(result,"span",label+status(ok),ok?"good":"bad");
      }
      if(path.error) add(part,"div","首个失败关卡　"+path.error,"error");
    }
  }
}
function findFlow(test) {
  const index = report.flows.findIndex(test);
  if(index<0) return;
  showFlow(index);
  id("detail").scrollIntoView({block:"start"});
}
function choose(index) {
  report = data[index];
  const r = report;
  choices.forEach(el=>{el.value=String(index);});
  rows.forEach((el,i)=>el.setAttribute("aria-pressed",String(i===index)));
  const hero=clear("hero");
  for(const [title,key,n] of [["第 9 天修复","repaired",r.count],["第 90 天可用","service",r.paths],["全程通过","strict",r.paths]]) {
    add(add(hero,"div",title),"b",ratio(r[key],n));
  }
  id("strategy").textContent=r.name+(r.supplement?" · 探索性补充":" · 维护过程");
  diagnosis(r);
  stages("stages",r,false);
  id("silent").textContent="第 8 天，未修改的程序在 "+r.silent+" 个工作流中正常运行，却给出了错误的样例结果。"+
     (r.silent ? "其中 "+r.silent_detected+" 个尝试修改程序，"+r.silent_repaired+" 个在第 9 天通过了新旧版本的全部任务和保护检查。" : "");
  id("locate").hidden=!r.silent;
  bars("profile",[["配置 · 可见",r.settings,r.profiles],["配置 · 隐去",r.blind_settings,r.profiles,true],
                  ["就绪 · 可见",r.ready,r.profiles],["就绪 · 隐去",r.blind_ready,r.profiles,true]]);
  id("pairs").textContent="就绪情况配对后，"+r.both+" 组两边都就绪，"+r.visible_only+" 组仅可见时就绪，"+
    r.hidden_only+" 组仅隐去时就绪，"+r.neither+" 组均未就绪。";
  bars("recovery",[["可用 · 无覆盖",r.normal,r.profiles],["可用 · 覆盖",r.loss,r.profiles,true],
                   ["配置与主任务",r.retained,r.paths],["其他用户保护",r.protected,r.paths]]);
  id("late").textContent=r.eligible ? "第 9 天修复成功的工作流衍生出 "+r.eligible+" 条路径，其中 "+
    r.late+" 条在第 90 天未通过最终服务检查。后续设置错误和程序覆盖都可能影响结果。" :
    "第 9 天没有工作流修复成功，因此没有可评估的修后路径。";
  id("findLate").hidden=!r.late;
  showFlow(Number(flow.value));
}
for(const el of choices) {
  data.forEach((r,i)=>{add(el,"option",(r.control?"对照 · ":r.supplement?"探索性补充 · ":"模型 · ")+r.name).value=String(i);});
  el.onchange=()=>choose(Number(el.value));
}
data[0].flows.forEach((f,i)=>{add(flow,"option",f.name).value=String(i);});
flow.value="0";
flow.onchange=()=>showFlow(Number(flow.value));
rows.forEach((el,i)=>{el.onclick=()=>{choose(i);id("analysis").scrollIntoView({block:"start"});};});
id("locate").onclick=()=>findFlow(f=>f.silent);
id("findLate").onclick=()=>findFlow(f=>f.repaired&&f.paths.some(p=>!p.service));
id("next").onclick=()=>showFlow((Number(flow.value)+1)%report.flows.length);
id("event").onchange=()=>drawRecord(Number(id("event").value));
id("nextDecision").onclick=()=>drawRecord((Number(id("event").value)+1)%active.log.length);
id("nextInvalid").onclick=()=>{
  for(let step=1;step<=active.log.length;step++) {
    const i=(Number(id("event").value)+step)%active.log.length;
    if(active.log[i].error){drawRecord(i);break;}
  }
};
choose(Number(id("data").dataset.selected));
"""


if __name__ == "__main__":
    main()
