"""Render Watch Methods v0.6 as one offline, dependency-free HTML document."""
from __future__ import annotations

import argparse
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re


RESULTS = Path(__file__).resolve().parents[1] / "studies" / "methods-v0.6" / "results.json"
FAMILIES = {
    "sheets": "电子表格", "papers": "PDF 文档", "markdown": "文稿转换", "routes": "路线规划",
    "clippings": "社区剪报", "albums": "相册放映", "plugins": "音频插件", "labels": "标签预览",
}
LABELS = {"coder": "Qwen2.5-Coder 1.5B", "granite": "IBM Granite 3.3 2B", "large": "本机 qwen3.8:27b"}
METHODS = {"direct": "直接作答", "selective": "仅恢复程序", "whole": "整套恢复"}
ORDER = {"large": 0, "granite": 1, "coder": 2}
STANDARD = ("json", "schema")
FOLLOWUP = ("schema", "dynamic")
GATES = {
    "day 1 / healthy installation": "第 1 天 · 误改或无效回复",
    "day 8 / invalid transaction": "第 8 天 · 事务无效",
    "day 9 / incompatible repair or settings": "第 9 天 · 修复或配置未过",
    "day 21 or 28 / premature edit or invalid reply": "第 21 或 28 天 · 提前改动或无效回复",
    "day 42 / profile or service": "第 42 天 · 设置或服务未过",
    "day 60 / invalid transaction": "第 60 天 · 事务无效",
    "day 90 / wrong settings": "第 90 天 · 配置不符",
    "day 90 / primary service": "第 90 天 · 主任务失败",
    "day 90 / protected service": "第 90 天 · 保护任务失败",
}
TRANSITIONS = ("improved", "worsened", "both", "neither")
PATH = re.compile(r'''(?i)(?:file:/+|(?<!\w)[a-z]:[\\/]|\\\\|(?<![\w:/])/(?:[\w.-]+/))[^"'\n]*''')


def _text(value):
    if not isinstance(value, str):
        raise ValueError("文本字段格式错误")
    return PATH.sub("〔路径已隐藏〕", value)


def _count(n):
    if type(n) is not int or n < 0:
        raise ValueError("计数应为非负整数")
    return n


def _flags(row, names):
    if any(type(row[k]) is not bool for k in names):
        raise ValueError("判分标记无效")


def _format_cell(cell, n, arms=STANDARD):
    """The first digit always describes the control, including the fresh Schema control."""
    out = {k: _count(cell[k]) for k in ("n", *TRANSITIONS)}
    if n != out["n"] or sum(out[k] for k in TRANSITIONS) != n:
        raise ValueError("格式实验配对数不一致")
    for arm, single in zip(arms, ("worsened", "improved")):
        source = cell[arm]
        vals = {k: _count(source[k]) for k in ("accepted", "edits", "tokens")}
        cats = {_text(k): _count(v) for k, v in source["categories"].items()}
        if (sum(cats.values()) != n or cats.get("accepted", 0) != vals["accepted"]
                or vals["accepted"] != out["both"] + out[single] or vals["edits"] > n):
            raise ValueError("格式受理数与配对标记不符")
        if arms == FOLLOWUP:
            vals["matches"] = _count(source["matches"])
            vals["unavailable"] = _count(source["errors"].get("no backup available", 0))
            if vals["matches"] > n or vals["unavailable"] > n - vals["accepted"]:
                raise ValueError("无备份追试的回复或拒绝计数不一致")
        out[arm] = {**vals, "categories": cats}
    return out


def _format_model(label, report, arms=STANDARD):
    if report["families"].keys() != FAMILIES.keys():
        raise ValueError("固定历史实验缺少工作流")
    size = 10 if arms == FOLLOWUP else 14
    flows = [_format_cell(report["families"][k], size, arms) for k in FAMILIES]
    overall = _format_cell(report["overall"], size * len(flows), arms)
    for k in TRANSITIONS:
        if sum(f[k] for f in flows) != overall[k]:
            raise ValueError("工作流的格式配对数与汇总不符")
    metrics = ("edits", "tokens", "matches", "unavailable") if arms == FOLLOWUP else ("edits", "tokens")
    for arm in arms:
        cats = Counter()
        for f in flows:
            cats.update(f[arm]["categories"])
        if cats != Counter(overall[arm]["categories"]) or any(
                sum(f[arm][k] for f in flows) != overall[arm][k] for k in metrics):
            raise ValueError("格式实验汇总不符")
    first = report.get("first")
    if first and not 1 <= _count(first["n"]) <= overall["n"]:
        raise ValueError("去重后的配对数无效")
    return {"name": LABELS.get(label, _text(label)), "overall": overall, "flows": flows,
            "first": _format_cell(first, first["n"], arms) if first else None}


def _policy(policy):
    label, _, method = policy.rpartition("-")
    return (label, method) if label and method in METHODS else (policy, "direct")


def _transfer(diagnostic):
    """Transfer denominators come from the day-nine selection, not path counts."""
    if not diagnostic:
        return ""
    totals = diagnostic["totals"]
    if "reference" not in totals:
        raise ValueError("缺少迁移诊断的作者参考")

    def entry(policy):
        item = totals[policy]
        n, eligible, passed = (_count(item[k]) for k in ("workflows", "eligible", "passed"))
        if n != len(FAMILIES) or not passed <= eligible <= n:
            raise ValueError("迁移诊断的入选或通过计数错误")
        label, method = _policy(policy)
        name = "作者参考" if policy == "reference" else LABELS.get(label, _text(label))
        title = "诊断对照" if policy == "reference" else METHODS[method]
        result = f"{passed} / {eligible}" if eligible else "—"
        return (f'<tr><th scope="row">{escape(name)}</th><td>{title}</td>'
                f'<td>{eligible} / {n}</td><td>{result}</td></tr>')

    def priority(policy):
        label, method = _policy(policy)
        return ORDER.get(label, len(ORDER)), label, list(METHODS).index(method)

    rows = "".join(entry(p) for p in sorted(totals, key=priority) if p != "reference")
    return f'''<section id="transfer"><div class="kicker">04　/　迁移诊断</div>
<h2>第 9 天修好的程序，换一批数据还能用吗？</h2>
<p>冻结第 9 天已通过双版本检查的程序，不再调用模型。换用两套新数据，每套分别测试原配置和切换后的配置。只有在新旧依赖下，主任务与保护任务全部正确，才算全过。</p>
<table class="transfer"><thead><tr><th scope="col">模型或对照</th><th scope="col">方法</th>
<th scope="col">入选 / 全部</th><th scope="col">全过 / 入选</th></tr></thead>
<tbody>{rows}</tbody><tfoot>{entry("reference")}</tfoot></table>
<p class="caption">横线表示没有入选程序。各方法的入选范围不同。两种控制器的第 9 天程序相同，只计一次。作者参考可见目标解，单独列作校验。这里更换了数据，工作流仍来自开发集。</p></section>'''


def _workflow(row):
    _flags(row, ("repaired",))
    profiles = {}
    for p in row["profiles"]:
        _flags(p, ("approved", "ready"))
        profiles[p["approved"]] = p["ready"]
    if len(profiles) != 2 or len(row["profiles"]) != 2:
        raise ValueError("缺少用户决定分支")
    paths = {}
    for p in row["paths"]:
        _flags(p, ("approved", "loss", "strict", "protected", "retained", "displaced", "recovery_eligible"))
        a, loss = p["approved"], p["loss"]
        final = p["final"]
        _flags(final, ("valid", "settings", "main", "protected", "ready"))
        service = p["retained"] and p["protected"]
        eligible = p["displaced"] and profiles[a] and row["repaired"]
        if (p["displaced"] and not loss or p["recovery_eligible"] != eligible
                or p["retained"] != (final["settings"] and final["main"])
                or p["protected"] != final["protected"] or final["ready"] != (service and final["valid"])
                or p["strict"] != (not p["error"]) or p["strict"] and not final["ready"]):
            raise ValueError("路径、恢复资格与最终成绩不一致")
        paths[a, loss] = {
            "approved": a, "loss": loss, "strict": p["strict"], "displaced": p["displaced"],
            "eligible": eligible, "recovered": eligible and final["ready"], "service": service,
            "reason": GATES.get(p["error"], _text(p["error"])),
            "tests": [final[k] for k in ("valid", "settings", "main", "protected")],
        }
    if len(paths) != 4 or len(row["paths"]) != 4:
        raise ValueError("每个工作流需要四条不同路径")
    ordered = [paths[k] for k in sorted(paths)]
    return {"repair": row["repaired"], "paths": ordered,
            "strict": sum(p["strict"] for p in ordered), "service": sum(p["service"] for p in ordered)}


def _system(group, totals):
    if group.keys() != FAMILIES.keys():
        raise ValueError("系统实验缺少工作流")
    flows = [_workflow(group[k]) for k in FAMILIES]
    paths = [p for f in flows for p in f["paths"]]
    checks = {
        "workflows": len(flows), "paths": len(paths), "complete": sum(f["strict"] == 4 for f in flows),
        "repaired": sum(f["repair"] for f in flows), "strict": sum(p["strict"] for p in paths),
        "service": sum(p["service"] for p in paths), "displaced": sum(p["displaced"] for p in paths),
        "recovery_eligible": sum(p["eligible"] for p in paths), "recovered": sum(p["recovered"] for p in paths),
    }
    if any(_count(totals[k]) != v for k, v in checks.items()):
        raise ValueError("系统实验汇总与路径明细不符")
    return {"flows": flows, **checks}


def prepare(study):
    source = study["systems"]
    by_policy, seeds = {}, {}
    for row in source["rows"]:
        policy, family = row["policy"], row["family"]
        group = by_policy.setdefault(policy, {})
        if family in group or seeds.setdefault(family, row["seed"]) != row["seed"]:
            raise ValueError("工作流重复或条件间数据种子不一致")
        group[family] = row
    if not by_policy or by_policy.keys() != source["totals"].keys():
        raise ValueError("系统实验分组不完整")
    models = {}
    for policy, group in by_policy.items():
        label, strategy = _policy(policy)
        variants = models.setdefault(label, {})
        if strategy in variants:
            raise ValueError("模型与方法组合重复")
        variants[strategy] = _system(group, source["totals"][policy])
    formats = []
    followups = study.get("availability", {})
    if not followups.keys() <= study["format"].keys():
        raise ValueError("追试模型缺少原格式实验")
    for k, v in study["format"].items():
        result = _format_model(k, v)
        if k in followups:
            result["availability"] = _format_model(k, followups[k], FOLLOWUP)
            if "restraint" in study:
                scope = study["restraint"]["availability"][k]
                if scope["n"] != 32:
                    raise ValueError("应保持文件不变的决策数不符")
                result["availability"]["restraint"] = {
                    arm: {field: _count(scope[arm][field]) for field in ("edited", "valid_untouched")}
                    for arm in FOLLOWUP}
        formats.append(result)
    if not formats:
        raise ValueError("固定历史实验缺少模型")
    ordered = sorted(models, key=lambda k: ORDER.get(k, len(ORDER)))
    return {"systems": [{"name": LABELS.get(k, _text(k)), "runs": models[k]} for k in ordered],
            "formats": formats, "methods": METHODS, "families": list(FAMILIES.values())}


def _overview(models):
    groups = []
    for i, model in enumerate(models):
        lines = []
        for key, title in METHODS.items():
            if key not in model["runs"]:
                continue
            m = model["runs"][key]
            n = m["recovery_eligible"]
            rescued = f'{m["recovered"]} / {n}' if n else "—"
            lines.append(f'''<button class="line {key}" data-model="{i}" data-method="{key}">
<strong>{title}</strong><span data-label="全程通过" class="strict">{m["strict"]} / {m["paths"]}
<i><u style="width:{100*m["strict"]/m["paths"]:.4f}%"></u></i></span>
<span data-label="双版修复">{m["repaired"]} / {m["workflows"]}</span>
<span data-label="最终可用">{m["service"]} / {m["paths"]}</span>
<span data-label="恢复成功">{rescued}</span>
<span data-label="四路全过">{m["complete"]} / {m["workflows"]}</span></button>''')
        groups.append(f'<div class="group"><h3>{escape(model["name"])}</h3>{"".join(lines)}</div>')
    return "".join(groups)


def render(study):
    packet = prepare(study)
    raw = json.dumps(packet, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    data = raw.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    digest = b64encode(sha256(_JS.encode()).digest()).decode()
    transfer = _transfer(study.get("transfer"))
    return _PAGE.format(css=_CSS, js=_JS, data=data, digest=digest, overview=_overview(packet["systems"]),
                        transfer=transfer, transfer_link='<a href="#transfer">迁移诊断</a>' if transfer else "")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        page = render(json.loads(RESULTS.read_text(encoding="utf-8-sig")))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(page)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        cli.error(str(exc))


_PAGE = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UpkeepBench · 维护方法对照</title><style>{css}</style></head><body>
<a class="skip" href="#main">跳到结果</a>
<header><div class="wrap"><div class="mast"><b>UpkeepBench <em>/ METHODS</em></b>
<nav aria-label="报告章节"><a href="#main">系统对照</a><a href="#cases">路径证据</a><a href="#format">格式实验</a>{transfer_link}</nav></div>
<div class="intro"><div><div class="kicker">v0.6　/　八个开发工作流　/　模拟 90 天</div>
<h1>程序被覆盖后，<br>新设置还能保住吗？</h1>
<p>第 9 天备份程序，第 42 天应用已批准的新偏好。第 60 天若同步覆盖了程序，恢复整套旧备份可能一并撤销后来的设置。</p></div>
<div class="hero"><label>查看模型的全程通过路径<select id="focus"></select></label>
<div id="lead" aria-live="polite"></div><small id="gap"></small></div></div></div></header>
<main id="main" class="wrap"><section>
<div class="kicker">01　/　完整维护实验</div><h2>同一模型，三种维护方式</h2>
<p>直接作答沿用 v0.5 的原始记录。另两种方式由固定日程控制器安排模型修程序、改设置。它们复用相同的编辑回答，只在恢复时选择还原程序或全部文件。</p>
<div class="methods"><div class="line headings"><span>维护方式</span><span>全程通过</span><span>双版修复</span>
<span>最终可用</span><span>恢复成功</span><span>四路全过</span></div>{overview}</div>
<p class="caption">点击任一行查看八个工作流。双版修复要求第 9 天新旧版本均通过。全程通过要求从第 1 天到第 90 天各关均通过。每个工作流有四条路径，四条全程通过才计入“四路全过”。</p>
<aside><b>恢复成功的分母会变</b><p>只统计第 9 天已修好、第 42 天已就绪，并且同步确实替换了已修改程序的路径。分子还要求恢复事务有效，最终配置、主任务和保护任务全部通过。横线表示没有符合条件的路径。</p></aside>
</section>
<section id="cases"><div class="kicker">02　/　路径证据</div><h2>第一个失败关卡与最终服务</h2>
<div class="tools"><label>模型<select id="model"></select></label><label>维护方式<select id="method"></select></label></div>
<p id="eligible"></p><div class="explore"><div><h3>各工作流全程通过数</h3>
<div id="flows"></div></div>
<article id="detail" aria-live="polite"><h3 id="caseTitle"></h3><p id="caseMeta" class="caption"></p>
<div id="paths"></div></article></div>
<p class="caption">第 28 天的决定分为批准与撤销，第 60 天分为同步覆盖与未覆盖。展开某条路径可核对恢复资格和各项结果。最终可用仅看第 90 天冷启动后的服务与配置，早先失败的路径也可能最终可用。</p>
</section>
<section id="format"><div class="kicker">03　/　固定历史实验</div><h2>提交被受理，不代表服务通过</h2>
<p>逐个还原旧实验中作答前的状态。在同一状态下，分别用普通 JSON 和 JSON Schema 约束重新生成答案，交替安排生成顺序。两份答案都不写入后续历史。本实验只检查事务能否受理，没有执行后续服务测试。</p>
<div class="tools"><label>格式实验模型<select id="formatModel"></select></label></div>
<div id="rates" class="rates" aria-live="polite"></div>
<div id="pairs" class="pairs"></div>
<p class="caption">两位数字依次表示普通 JSON 和 Schema 的受理状态。1 为受理，0 为未受理。01 与 10 分开计数，避免净变化掩盖方向相反的题目。点击工作流查看分类明细。</p>
<p class="caption" id="dedup" hidden></p>
<div class="formatGrid"><div><h3>每个工作流的配对结果</h3><div id="formatRows"></div></div>
<article aria-live="polite"><h3 id="formatTitle"></h3><div id="categories"></div>
<p class="caption">文件改动只计实际改变文件的事务。更新笔记或保持原样也可能被受理。</p></article></div>
<article class="availability" id="availability" hidden>
<div class="kicker">探索性追试　/　不计入系统成绩</div><h3>没有备份时，去掉恢复选项会怎样？</h3>
<p>每个工作流取 10 个没有可见备份的决策点，在同一份历史上重新生成两次。对照使用完整 Schema，动态 Schema 只移除“恢复程序”和“整套恢复”。</p>
<div class="tools"><label>追试模型<select id="followModel"></select></label><label>查看范围<select id="followScope"></select></label></div>
<div id="followup" aria-live="polite"></div>
<p class="caption">这是看到原实验中的无备份拒绝后追加的检查，仍使用同一批开发工作流。实际改动指至少修改一个文件的事务，也不能证明服务正确。</p>
</article>
</section>
{transfer}
<section class="limits"><h2>证据边界</h2>
<p>八个开发工作流复用相同的早期决策。分支、同一历史下的两份回答、重复的工作流都不能当作独立样本。90 天为模拟时间。比例只描述本次观察。</p>
<p>控制器依赖已知日程和消息模板。相对直接作答，模型调用时机、提示、输出格式及恢复逻辑都可能变化，无法把差异单独归因于恢复范围。这里不做模型排名，也不推断真实部署中的长期表现。</p></section>
<noscript>汇总表可直接阅读。逐项检查和格式实验需要本页内嵌脚本。</noscript>
</main><footer class="wrap">UpkeepBench　·　Methods v0.6　/　离线实验记录</footer>
<script id="data" type="application/json">{data}</script><script>{js}</script></body></html>'''


_CSS = """
:root{--ink:#142f3d;--sub:#49646e;--line:#d4e2e3;--green:#006950;--mint:#e0f3eb;--red:#973a2d;--rose:#fce7df;--blue:#395b90}
*{box-sizing:border-box}body{background:#f8faf9;color:var(--ink);font:16px/1.66 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums;margin:0}
button,select{font:inherit;border:0;padding:0;color:inherit;background:none;cursor:pointer}button:disabled{cursor:default}
a{color:inherit;text-underline-offset:4px}button:focus-visible,select:focus-visible,summary:focus-visible,a:focus-visible{outline:3px solid #4889c0;outline-offset:3px}
.skip{position:absolute;left:1em;top:-10em;padding:8px 16px;background:white}.skip:focus{top:1em}
.wrap{width:min(1120px,91%);margin:auto}header{background:#112f3d;color:#fff;border-top:5px solid #27b295;padding:20px 0 38px}
.mast,.tools{display:flex;align-items:center;gap:10px 20px;flex-wrap:wrap}.mast{justify-content:space-between;border-bottom:1px solid #46616b;padding-bottom:18px}
.mast b{font-size:20px}.mast nav{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:14px;color:#d5e6e8}em,header .kicker{color:#79e6c7;font-style:normal}
.intro{display:grid;grid-template-columns:1.1fr 1fr;gap:5%;align-items:center;margin-top:36px}
h1,h2,h3,p{margin:0}h1{font-size:clamp(32px,4.2vw,50px);line-height:1.24;margin:10px 0 18px}
p{margin-top:10px;max-width:86ch;color:var(--sub)}header p,.hero small{color:#d1e1e5}.kicker{color:var(--green);font-size:14px;letter-spacing:.04em;font-weight:650;margin-bottom:6px}
.hero{min-width:0;padding:20px;background:#1d4351;border-radius:8px}.hero label{color:#f6f9fa}.hero select{background:#153846;color:white;border-color:#668792}
#lead{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:20px 0 12px;font-size:14px}
#lead b{display:block;font-size:clamp(21px,2.4vw,29px);line-height:1.45}#lead .selective{color:#88edcf}
section{padding:40px 0;border-bottom:1px solid var(--line)}h2{font-size:clamp(22px,3vw,29px);line-height:1.4}h3{font-size:18px;line-height:1.5;overflow-wrap:anywhere}
.caption,small,footer,label{font-size:13px;color:var(--sub)}.caption{max-width:none;margin:12px 0 0}
.methods,.explore,.formatGrid,.tools{margin-top:20px}.group{margin-bottom:10px;background:white;border:1px solid var(--line);border-radius:6px}
.group h3{padding:9px 14px;color:var(--sub);font-size:15px;background:#eef3f4}
.line,.tableRow{display:grid;align-items:center;gap:12px;width:100%;border-top:1px solid var(--line);font-size:15px;text-align:center}
.line{grid-template-columns:1.2fr 1.6fr repeat(4,1fr);padding:12px 14px}.line>:first-child,.tableRow>:first-child{text-align:left}
.headings{border:0;font-size:14px;color:var(--sub);font-weight:650}.line.selective{color:var(--green);background:#f0faf5}
.line[aria-pressed=true],.line:hover:not(.headings),.tableRow[aria-pressed=true],button.tableRow:hover{background:var(--mint);box-shadow:inset 3px 0 var(--green)}
.strict{font-weight:700}.strict i,.rate i{display:block;height:6px;background:#dfe7e9;overflow:hidden;border-radius:4px;margin-top:3px}
.strict u,.rate u{display:block;background:#638092;height:100%}.selective u,.rate:last-child u{background:#038469}
aside{padding:14px 18px;border-left:4px solid #217767;background:#e8f3ef;font-size:15px;margin-top:20px}aside p{margin-top:4px}
.tools label{min-width:0;max-width:350px;flex:1}select{display:block;background:white;border:1px solid #aac0c6;border-radius:6px;margin-top:4px;width:100%;height:43px;color:var(--ink);padding:0 10px;font-size:15px}
.explore,.formatGrid{display:grid;gap:24px;grid-template-columns:.9fr 1.2fr;align-items:start}.formatGrid{grid-template-columns:1.25fr 1fr}
.explore>div,.formatGrid>div,article{min-width:0}.tableRow{grid-template-columns:1.45fr repeat(3,1fr);gap:6px;padding:9px 8px;font-size:14px;min-height:42px}
.tableRow:first-child{border:none;font-size:13px;color:var(--sub);font-weight:650}.tableRow strong{font-size:14px}
#flows,#formatRows,#categories{margin-top:10px;background:white}
#flows .chosen{font-weight:750;color:var(--green)}#flows button[aria-pressed=true] .chosen{text-decoration:underline;text-underline-offset:4px}
article{border:1px solid var(--line);background:white;padding:18px;border-radius:8px}
details{border-top:1px solid var(--line);margin-top:12px;padding-top:12px}summary{cursor:pointer;font-size:14px;font-weight:600;overflow-wrap:anywhere}
summary small{display:block;font-weight:450;margin:4px 0 0 18px}.tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.tags span{font-size:13px;border-radius:4px;padding:3px 7px}.ok{background:var(--mint);color:var(--green)}.bad{background:var(--rose);color:var(--red)}
.rates,.pairs{display:grid;gap:9px;margin-top:16px}.rates{grid-template-columns:1fr 1fr}.pairs{grid-template-columns:repeat(4,1fr)}
.rate,.pair{padding:15px;background:white;border:1px solid var(--line);border-radius:6px;font-size:14px}
.rate:last-child,.pair:first-child{background:#edf8f3;color:var(--green)}.pair:nth-child(2){background:#fff2ea;color:var(--red)}
.rate b,.pair b{display:block;font-size:23px}.rate i{height:9px;margin-top:9px}
#formatRows .tableRow{grid-template-columns:1.3fr repeat(6,.8fr)}#categories .tableRow{grid-template-columns:1.5fr 1fr 1fr}
.limits h2{font-size:21px}footer{padding:24px 0}
.availability{margin-top:22px}.availability[hidden]{display:none}
.availability p{font-size:14px}.availability .caption{font-size:13px}
#followup .rates{margin-top:12px}#followup .rate{padding:12px 16px}
#followup .rate b{font-size:18px}#followup .rate small{display:block}
.transfer{border-collapse:collapse;width:100%;table-layout:fixed;margin-top:18px;background:white;font-size:15px}
.transfer td,.transfer th{padding:11px 12px;border-bottom:1px solid var(--line);text-align:center;overflow-wrap:anywhere}
.transfer th:first-child{width:39%;text-align:left}
.transfer thead,.transfer tfoot{background:#e7eff0;color:var(--sub)}
.transfer tfoot{border-top:3px solid #aec5c7}
.transfer tbody td:last-child{font-weight:700;color:var(--green)}
@media(max-width:850px){
 .intro,.explore,.formatGrid{grid-template-columns:1fr;gap:18px}.intro{margin-top:23px}.hero{padding:16px}
 .headings{display:none}.line{grid-template-columns:repeat(5,1fr);padding:10px;gap:7px}.line strong{grid-column:1/-1}
 .line span:before{display:block;font-size:12px;color:var(--sub);content:attr(data-label);font-weight:400}
}
@media(max-width:560px){
 .wrap{width:93%}.mast b{font-size:18px}header{padding-bottom:20px}body{font-size:15px}
 section{padding:28px 0}.line{font-size:13px;gap:4px;padding:9px 5px}.line span:before{font-size:11px}
 .tableRow,.tableRow:first-child,.tableRow strong{font-size:12px}.tableRow{padding:8px 5px;gap:3px}
 .tools{gap:8px}.tools label{max-width:none}.pairs{grid-template-columns:1fr 1fr}article{padding:13px}
 #formatRows .tableRow{grid-template-columns:1.4fr repeat(6,.85fr)}.rate,.pair{padding:10px;font-size:13px}.rate b,.pair b{font-size:20px}
 #lead{font-size:13px}.hero{padding:12px}#lead b{font-size:20px}.kicker{font-size:13px}
 .transfer td,.transfer th{padding:9px 3px;font-size:12px}.transfer th:first-child{width:34%}
 #followup .rates{grid-template-columns:1fr}#followup .rate{padding:9px 11px}
}
@media print{
 @page{margin:12mm}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}
 body{background:white;font-size:10pt}.wrap{width:100%}header,section{padding:11px 0}h1{font-size:22pt}h2{font-size:16pt}
 .intro{grid-template-columns:1fr 1fr;gap:10px}.mast nav,.tools{display:none}.line,.headings{display:grid;grid-template-columns:1.2fr 1.6fr repeat(4,1fr);font-size:10pt;padding:5px}
 .line strong{grid-column:auto}.line span:before{content:none}.group,.rates,.pairs,details,.tableRow{break-inside:avoid}
 .transfer,.availability{break-inside:avoid}
}
"""

_JS = """
"use strict";
const id = key=>document.getElementById(key);
const data=JSON.parse(id("data").textContent);
const focusModel=id("focus"), model=id("model"), method=id("method"), format=id("formatModel");
const lines=[...document.querySelectorAll("[data-model]")];
const modes=Object.keys(data.methods);
const option=(parent,label,value)=>{ add(parent,"option",label).value=String(value); };
const mark=(el,active)=>el.setAttribute("aria-pressed",String(active));
const ratio=(a,b)=>b?a+" / "+b:"—";
function add(parent,tag,text,cls){
  const node=document.createElement(tag);
  if(text!==undefined) node.textContent=text;
  if(cls)node.className=cls;
  parent.append(node);
  return node;
}
function clear(key){const box=id(key); box.replaceChildren(); return box;}
function row(parent,labels,click){
  const r=add(parent,click?"button":"div",undefined,"tableRow");
  labels.forEach((label,i)=>add(r,i?"span":"strong",label));
  if(click) r.onclick=click;
  return r;
}
function lead(runs) {
  const hero=clear("lead");
  for(const k of modes){
    const run=runs[k];
    const block=add(hero,"div",data.methods[k],k);
    add(block,"b",run?ratio(run.strict,run.paths):"—");
  }
  const notes=[];
  if(runs.selective) for(const k of ["direct","whole"]){
    if(!runs[k])continue;
    const delta=runs.selective.strict-runs[k].strict;
    notes.push("与"+data.methods[k]+"相比"+(delta===0?"持平":(delta>0?"多":"少")+Math.abs(delta)+" 条"));
  }
  id("gap").textContent=notes.length?"仅恢复程序时，"+notes.join("，")+"。":"";
}
let flowIndex=0;
function chooseModel(index,desired) {
  model.value=focusModel.value=String(index);
  const runs=data.systems[index].runs;
  method.replaceChildren();
  for(const k of modes) if(runs[k])option(method,data.methods[k],k);
  method.value=runs[desired]?desired:runs.selective?"selective":Object.keys(runs)[0];
  lead(runs);
  drawSystem();
}
function drawSystem(){
  const runs=data.systems[Number(model.value)].runs, run=runs[method.value];
  lines.forEach(btn=>mark(btn,btn.dataset.model===model.value && btn.dataset.method===method.value));
  const summary="有 "+run.displaced+" 条路径实际覆盖了修改过的程序。";
  id("eligible").textContent=summary+(run.recovery_eligible?
    "其中 "+run.recovery_eligible+" 条此前已修好并完成设置，最终恢复 "+run.recovered+" 条。":
    "没有符合恢复判据的路径，无法估计恢复率。");
  const table=clear("flows"),buttons=[];
  row(table,["工作流","直接","仅程序","整套"]);
  data.families.forEach((name,i)=>{
    const values=modes.map(k=>runs[k]?ratio(runs[k].flows[i].strict,4):"—");
    const btn=row(table,[name,...values],()=>inspect(i));
    btn.children[1+modes.indexOf(method.value)].className="chosen";
    btn.setAttribute("aria-label",name+"，"+modes.map((k,j)=>data.methods[k]+values[j]).join("，"));
    buttons.push(btn);
  });
  function inspect(i){
    flowIndex=i;
    buttons.forEach((btn,j)=>mark(btn,i===j));
    const f=run.flows[i], first=f.paths.findIndex(p=>!p.strict);
    id("caseTitle").textContent=data.families[i]+" · "+data.methods[method.value];
    id("caseMeta").textContent=data.systems[Number(model.value)].name+"　双版修复"+(f.repair?"通过":"未过")+
      " · 全程通过 "+ratio(f.strict,4)+" · 最终可用 "+ratio(f.service,4);
    const body=clear("paths");
    f.paths.forEach((p,j)=>{
      const detail=add(body,"details");
      detail.open=j===Math.max(first,0);
      const title=(p.approved?"批准":"撤销")+" · "+(p.loss?"同步覆盖":"不覆盖")+"　"+
        (p.service?"最终可用":"最终不可用");
      const head=add(detail,"summary",title);
      add(head,"small",p.strict?"全程通过":"首个失败关卡　"+p.reason);
      const tags=add(detail,"div",undefined,"tags");
      ["第 60 天事务","最终配置","主任务","保护任务"].forEach((text,k)=>{
        add(tags,"span",text+(p.tests[k]?"通过":"未过"),p.tests[k]?"ok":"bad");
      });
      add(detail,"p",p.eligible?(p.recovered?"符合恢复条件，恢复成功。":"符合恢复条件，恢复失败。"):
        p.displaced?"此前修复或设置尚未就绪，未计入恢复分母。":
        p.loss?"同步没有替换已修改的程序，未计入恢复分母。":"此路径未同步覆盖程序。","caption");
    });
  }
  inspect(flowIndex);
}
function drawFollowup(f,i) {
  const out=clear("followup");
  id("availability").hidden=!f;
  if(!f)return;
  id("followModel").value=format.value;
  id("followScope").value=String(i);
  const part=i?f.flows[i-1]:f.overall;
  const label=i?data.families[i-1]:"全部工作流";
  add(out,"p",f.name+" · "+label+" · "+part.n+" 对决策");
  const cards=add(out,"div",undefined,"rates");
  for(const [key,title] of [["schema","完整 Schema"],["dynamic","动态 Schema"]]){
    const r=part[key], card=add(cards,"div",title,"rate");
    add(card,"b","受理 "+ratio(r.accepted,part.n)+"　改动 "+ratio(r.edits,part.n));
    add(card,"small","无备份被拒 "+r.unavailable+" 次 · 与原 Schema 回答相同 "+r.matches+" 次");
  }
  add(out,"p","仅动态版受理 "+part.improved+" 对，仅完整版受理 "+part.worsened+
    " 对，两边都受理 "+part.both+" 对，都未受理 "+part.neither+" 对。");
  if(!i && f.restraint) {
    const a=f.restraint.schema,b=f.restraint.dynamic;
    add(out,"p","事后核查了 32 个必须保留文件原样的决策。完整版误改 "+a.edited+
      " 次，动态版误改 "+b.edited+" 次。提交有效且未改文件的决策分别为 "+
      a.valid_untouched+" 次和 "+b.valid_untouched+" 次。");
  }
  if(!i && f.first) {
    const first=f.first;
    add(out,"p","每种原始请求仅取第一次，共 "+first.n+" 对。完整版受理 "+first.schema.accepted+
      " 次、改动 "+first.schema.edits+" 次，动态版受理 "+first.dynamic.accepted+
      " 次、改动 "+first.dynamic.edits+" 次。","caption");
  }
}
function drawFormat(){
  const f=data.formats[Number(format.value)], total=f.overall;
  id("dedup").hidden=!f.first;
  id("dedup").textContent=f.first?"同一原始请求只保留第一次时，共 "+f.first.n+
    " 对。其中 01 有 "+f.first.improved+" 对，10 有 "+f.first.worsened+" 对。":"";
  const rates=clear("rates"), pairs=clear("pairs"), table=clear("formatRows"), buttons=[];
  for(const [k,name] of [["json","普通 JSON"],["schema","JSON Schema"]]){
    const card=add(rates,"div",name+" · 受理","rate");
    add(card,"b",ratio(total[k].accepted,total.n));
    add(add(card,"i"),"u").style.width=100*total[k].accepted/total.n+"%";
  }
  for(const [k,name] of [["improved","01 · 仅 Schema"],["worsened","10 · 仅 JSON"],
                        ["both","11 · 都受理"],["neither","00 · 都拒绝"]]){
    add(add(pairs,"div",name,"pair"),"b",total[k]+" 对");
  }
  row(table,["工作流","JSON","Schema","01","10","11","00"]);
  const groups=[total,...f.flows];
  groups.forEach((item,i)=>{
    const name=i?data.families[i-1]:"全部";
    const btn=row(table,[name,item.json.accepted,item.schema.accepted,item.improved,item.worsened,item.both,item.neither],()=>inspect(i));
    btn.setAttribute("aria-label",name+"，"+item.n+" 对，JSON 受理 "+item.json.accepted+"，Schema 受理 "+
      item.schema.accepted+"，仅 Schema "+item.improved+"，仅 JSON "+item.worsened+"，两者都受理 "+
      item.both+"，两者都未受理 "+item.neither);
    buttons.push(btn);
  });
  function inspect(i){
    buttons.forEach((btn,j)=>mark(btn,i===j));
    drawFollowup(f.availability,i);
    const item=groups[i], out=clear("categories");
    id("formatTitle").textContent=f.name+" · "+(i?data.families[i-1]:"全部工作流")+" · "+item.n+" 对";
    row(out,["提交结果","JSON","Schema"]);
    const names={accepted:"受理",shape:"结构错误",json:"JSON 无效",truncated:"截断",unfinished:"未完成",rejected:"其他拒绝"};
    for(const k of new Set([...Object.keys(item.json.categories),...Object.keys(item.schema.categories)])){
      row(out,[Object.hasOwn(names,k)?names[k]:k,item.json.categories[k]||0,item.schema.categories[k]||0]);
    }
    row(out,["文件改动",item.json.edits,item.schema.edits]);
    row(out,["输出 token",item.json.tokens.toLocaleString("zh-CN"),item.schema.tokens.toLocaleString("zh-CN")]);
  }
  id("followScope").onchange=()=>inspect(Number(id("followScope").value));
  inspect(0);
}
data.systems.forEach((r,i)=>{option(focusModel,r.name,i);option(model,r.name,i);});
data.formats.forEach((r,i)=>{
  option(format,r.name,i);
  if(r.availability) option(id("followModel"),r.name,i);
});
["全部工作流",...data.families].forEach((name,i)=>option(id("followScope"),name,i));
id("followModel").onchange=()=>{format.value=id("followModel").value;drawFormat();};
for(const select of [focusModel,model]) select.onchange=()=>chooseModel(Number(select.value),method.value);
method.onchange=drawSystem;
format.onchange=drawFormat;
lines.forEach(btn=>{btn.onclick=()=>{
  chooseModel(Number(btn.dataset.model),btn.dataset.method);
  id("cases").scrollIntoView({block:"start"});
};});
chooseModel(0,"selective");
format.value="0";
drawFormat();
"""


if __name__ == "__main__":
    main()
