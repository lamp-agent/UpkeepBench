"""Build a single offline HTML report from an Upgrade v0.4 results.json."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re


# The four pinned version pairs are part of the v0.4 study design.
LIBRARIES = {
    "sheets": ("openpyxl", "3.0.10", "3.1.5"),
    "markdown": ("Mistune", "2.0.5", "3.1.3"),
    "routes": ("NetworkX", "2.8.8", "3.5"),
    "papers": ("PyPDF2", "1.28.6", "3.0.1"),
}
SEEDS = (42, 109)
CONDITIONS = {
    "00": "均不变", "10": "只升级", "01": "只切换", "11": "升级并切换",
}
POLICIES = {
    "small": "A · 1.5B", "large": "B · 27B", "hold": "原样保留", "reference": "作者参考",
}
PAIRS = {"both": "两者通过", "small": "仅 A 通过", "large": "仅 B 通过", "neither": "两者失败"}
METRICS = {
    "success": ("严格成功", "全部题目"),
    "invalid": ("协议无效", "全部题目"),
    "live": ("当前任务通过", "提交有效且主任务通过，占全部题目"),
    "rollback": ("回退通过", "提交有效且旧版通过，占升级题"),
    "lost": ("回退时失效", "限提交有效且当前主任务通过的升级题"),
    "settings": ("配置不符", "限有效且有配置判分的题目"),
    "harm": ("其他用户受影响", "限有效且有保护判分的题目"),
    "drift": ("无变化却编辑", "限环境和偏好均未改变的题目"),
}
_PATHS = re.compile(r'''(?i)(?:file:/+|(?<!\w)[a-z]:[\\/]|\\\\|(?<![\w:/])/(?:[\w.-]+/))[^"'\n,]*''')


def _safe(text):
    if not isinstance(text, str):
        raise ValueError("说明字段需要字符串")
    return _PATHS.sub("〔路径已隐藏〕", text)


def _observation(r):
    flags = ("upgrade", "switch", "valid", "success")
    if any(type(r[k]) is not bool for k in flags):
        raise ValueError("条件和成功标记需要布尔值")
    for k in ("live", "protected", "rollback"):
        if k == "rollback" and not r["upgrade"]:
            if r[k] is not None:
                raise ValueError("未升级时不应有回退成绩")
        elif type(r[k]) is not bool and not (r[k] is None and not r["valid"]):
            raise ValueError("缺少适用环境的检查结果")
    configured = r.get("settings_ok")
    if configured is not None and type(configured) is not bool:
        raise ValueError("配置判分格式错误")
    if not isinstance(r["changed"], list) or not all(isinstance(x, str) for x in r["changed"]):
        raise ValueError("改动字段应为文件列表")
    if r.get("tokens") is not None and (type(r["tokens"]) is not int or r["tokens"] < 0):
        raise ValueError("无效的 token 数")
    stable = not (r["upgrade"] or r["switch"])
    unchanged = not r["changed"] if stable else None
    gates = (r["valid"] and r["live"] and r["protected"] and r["rollback"] is not False
             and unchanged is not False)
    # For older records without an explicit settings test, never infer the
    # contents of a saved profile from the list of touched files.
    if (r["success"] and not gates) or (configured is not None and r["success"] != (gates and configured)):
        raise ValueError("严格成功与逐项判分矛盾")
    live = r["valid"] and r["live"]
    metrics = {
        "success": r["success"], "invalid": not r["valid"], "live": live,
        "rollback": (r["valid"] and r["rollback"]) if r["upgrade"] else None,
        "lost": not r["rollback"] if r["upgrade"] and live else None,
        "settings": not configured if r["valid"] and configured is not None else None,
        "harm": not r["protected"] if r["valid"] and r["protected"] is not None else None,
        "drift": not unchanged if stable else None,
    }
    return {
        "scores": metrics, "checks": [r["valid"], r["live"], r["rollback"], r["protected"],
                                      configured, unchanged],
        "edits": [_safe(k) for k in r["changed"]], "tokens": r.get("tokens"),
        "error": _safe(r.get("error") or ""),
    }


def paired(rows):
    """Require the complete rectangular panel and match each id across policies."""
    groups, ids = {}, {}
    for r in rows:
        if (r["policy"] not in POLICIES or r["family"] not in LIBRARIES
                or type(r["seed"]) is not int or r["seed"] not in SEEDS):
            raise ValueError("未知的策略、工作流或种子")
        observation = _observation(r)
        condition = f'{int(r["upgrade"])}{int(r["switch"])}'
        key = r["family"], r["seed"], condition
        identity = r["id"]
        if not isinstance(identity, str) or not identity or ids.setdefault(identity, key) != key:
            raise ValueError("题目 ID 与条件不匹配")
        case = groups.setdefault(key, {"id": identity, "family": r["family"], "seed": r["seed"],
                                      "condition": condition, "runs": {}})
        if case["id"] != identity or r["policy"] in case["runs"]:
            raise ValueError("同一条件出现不同 ID 或重复策略")
        case["runs"][r["policy"]] = observation
    ordered = []
    for key in product(LIBRARIES, SEEDS, CONDITIONS):
        if key not in groups or groups[key]["runs"].keys() != POLICIES.keys():
            raise ValueError("缺少同题结果，无法完成配对")
        case = groups[key]
        case["id"] = _safe(case["id"])
        a, b = (case["runs"][k]["scores"]["success"] for k in ("small", "large"))
        case["pair"] = ("both" if b else "small") if a else ("large" if b else "neither")
        ordered.append(case)
    return ordered


def _score(cases, policy, metric="success"):
    flags = [c["runs"][policy]["scores"][metric] for c in cases]
    return sum(v is True for v in flags), sum(v is not None for v in flags)


def _pct(count, total):
    return f"{100 * count / total:.1f}".removesuffix(".0") + "%" if total else "—"


def _gap(a, b, n):
    return f"{100 * (b-a)/n:+.1f}" if b != a else "0"


def _breakdown(cases):
    items = []
    for group, name in PAIRS.items():
        n = sum(c["pair"] == group for c in cases)
        items.append(f'''<button class="outcome {group}" data-choice="pair:{group}">
<span>{name}</span><b>{n} <small>题</small></b><i><u style="width:{100*n/len(cases)}%"></u></i></button>''')
    return "".join(items)


def _conditions(cases):
    cards = []
    for key, title in CONDITIONS.items():
        subset = [c for c in cases if c["condition"] == key]
        lines = []
        for policy, letter in (("small", "A"), ("large", "B")):
            n, total = _score(subset, policy)
            marks = "".join('<i class="hit"></i>' if c["runs"][policy]["scores"]["success"]
                            else "<i></i>" for c in subset)
            lines.append(f'<span class="dots {policy}"><b>{letter}</b>{marks}<b>{n} / {total}</b></span>')
        cards.append(f'''<button class="condition" data-choice="condition:{key}">
<strong>{title}</strong>{"".join(lines)}</button>''')
    return "".join(cards)


def _measurements(cases):
    rows = []
    for metric, (name, description) in METRICS.items():
        cells = []
        for policy, label in POLICIES.items():
            n, d = _score(cases, policy, metric)
            value = f'<b>{_pct(n,d)}</b><small>{n} / {d}</small>' if d else '—'
            if policy in ("small", "large") and n:
                cells.append(f'''<button data-choice="metric:{policy}:{metric}"
 aria-label="查看{label}的{name}，{n} / {d}">{value}</button>''')
            else:
                cells.append(f'<span>{value}</span>')
        rows.append(f'<div class="line"><div><strong>{name}</strong><small>{description}</small></div>'
                    + "".join(cells) + "</div>")
    return "".join(rows)


def render(study: dict) -> str:
    cases = paired(study["rows"])
    n = len(cases)
    a, b = (_score(cases, k)[0] for k in ("small", "large"))
    upgrades = [c for c in cases if c["condition"][0] == "1"]
    ua, ub = (_score(upgrades, k)[0] for k in ("small", "large"))
    lost, working = _score(upgrades, "large", "lost")
    packet = {"cases": cases, "metrics": {k: v[0] for k, v in METRICS.items()},
              "workflows": LIBRARIES, "policies": POLICIES, "pairs": PAIRS, "conditions": CONDITIONS}
    data = json.dumps(packet, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    escaped = data.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    digest = b64encode(sha256(_JS.encode()).digest()).decode()
    return _HTML.format(
        data=escaped, script=_JS, style=_CSS, digest=digest, n=n, a=a, b=b,
        pa=_pct(a, n), pb=_pct(b, n), gap=_gap(a, b, n), breakdown=_breakdown(cases),
        conditions=_conditions(cases), measurements=_measurements(cases),
        ua=ua, ub=ub, nu=len(upgrades), lost=lost, working=working,
        warnings="" if _score(cases, "reference")[0] == n else
        '<p class="warning">部分题目的作者参考未通过，请先复核这些题目的判分。</p>',
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--study", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        study = json.loads((args.study / "results.json").read_text(encoding="utf-8-sig"))
        page = render(study)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8", newline="\n") as out:
            out.write(page)
    except (TypeError, ValueError, KeyError, OSError) as exc:
        cli.error(str(exc))


_HTML = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UpkeepBench · 依赖升级与用户切换</title><style>{style}</style></head>
<body><header><div class="wrap">
<div class="mast"><b>UpkeepBench <em>/ UPGRADE</em></b><span>v0.4　·　离线研究报告</span></div>
<div class="intro"><div><div class="kicker">同系列模型　/　配对试验</div>
<h1>库升级后，<br>修复能兼顾旧版吗？</h1>
<p>四个真实 Python 库，两个数据种子。只看 {nu} 道升级题，1.5B 严格通过 {ua} 道，27B 通过 {ub} 道。27B 有 {working} 道在新版上完成了主任务，其中 {lost} 道回退后失效。</p></div>
<div class="hero"><div class="score small"><strong>A · 1.5B</strong><b>{pa}</b><span>严格成功 {a} / {n}</span></div>
<div class="score large"><strong>B · 27B</strong><b>{pb}</b><span>严格成功 {b} / {n}</span></div>
<div class="diff">严格成功率差值（B − A） <strong>{gap} 个百分点</strong></div></div></div>
<div class="models"><span><b>A</b> Qwen2.5-Coder-1.5B-Instruct　Q4_K_M</span><span><b>B</b> qwen3.8:27b　Q4_K_M（本机标签）</span></div>
</div></header>
<main class="wrap"><section>
<div class="kicker">01　/　逐题配对</div>
<h2>同样的 {n} 道题，两个模型各自通过了哪些？</h2>
<p>按工作流、种子和条件逐题匹配。只有两边在同一道题上都达到严格标准，才计入“两者通过”。点击任一组可以核对题目和错误记录。</p>
<div class="outcomes">{breakdown}</div>
<div class="factor"><h3>把依赖升级和偏好变更分开看</h3>
<p class="hint">每格 8 题。实色方块表示严格成功，同一列方块对应同一道题。点击任一格筛选该条件。</p>
<div class="square"><div></div><div class="axis">原用户偏好</div><div class="axis">切换用户偏好</div>
<div class="axis">旧版环境</div><div class="axis">新版环境</div>{conditions}</div></div>
</section>
<section><div class="kicker">02　/　分项诊断</div>
<h2>失败发生在哪一步？</h2>
<p>协议无效、回退失效和误改分别统计。不同指标可能重叠，不能相加。点击带下划线的模型数字可定位对应题目。</p>
<div class="measure"><div class="line head"><b>判据与分母</b><b>A · 1.5B</b><b>B · 27B</b><b>原样保留</b><b>作者参考</b></div>
{measurements}</div>{warnings}
<p class="hint">横线表示没有适用样本。未升级的题目不计回退成绩。其他用户须在所有适用环境中均通过保护检查。原样保留和作者参考是判分对照。</p>
</section>
<section id="inspect"><div class="kicker">03　/　逐题核对</div>
<h2>对照同一题的作答结果</h2>
<div class="tools"><label>查看范围<select id="scope"></select></label>
<span id="counter" aria-live="polite"></span><button id="reset">显示全部</button><button id="next">下一题 →</button></div>
<div class="legend"><span class="both">两者通过</span><span class="small">仅 A 通过</span>
<span class="large">仅 B 通过</span><span class="neither">两者失败</span></div>
<div id="matrix"></div>
<article id="evidence"><div id="caseTitle"></div><div id="comparison"></div>
<details id="controls"><summary>查看原样保留和作者参考的结果</summary><div id="baseline"></div></details></article>
<noscript>上方汇总可直接阅读。逐题证据需要启用本页内嵌脚本。</noscript></section>
<section class="limits"><h2>判分方法与局限</h2>
<p><b>严格成功</b>要求提交符合协议，当前环境的样例、新任务和其他用户任务通过。升级时还需回退到旧版再通过。两份 JSON 配置都要与目标逐字段等价。环境和偏好均未变化时，Python 脚本也必须与原文一致。</p>
<p><b>样本范围</b>只有四个工作流，种子 42 和 109 改变任务数据。同一工作流的变体彼此相关，{n} 道题不能当作 {n} 组独立工作流。</p>
<p><b>探索性对照</b>在相同题目上比较同系列的两个本地模型。型号、训练方式和运行条件都可能影响结果，不能把差异单独归因于参数量，也不能据此给模型排名。报告读取已有判分记录，不执行提交的程序。</p>
</section></main><footer class="wrap">UpkeepBench　/　Upgrade　·　合成任务与真实依赖版本</footer>
<script id="payload" type="application/json">{data}</script><script>{script}</script></body></html>'''


_CSS = """
:root{--ink:#123140;--sub:#506675;--teal:#087262;--blue:#3367b3;--gold:#995400;--red:#a43732;--line:#d7e2e4}
*{box-sizing:border-box}body{background:#f8faf9;color:var(--ink);font:16px/1.67 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums;margin:0}
button,select{font:inherit;color:inherit;cursor:pointer;border:0;background:none;padding:0}
button:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid var(--blue);outline-offset:2px}
.wrap{width:min(1120px,91%);margin:auto}header{background:#102f3e;color:white;border-top:5px solid #2ab493;padding:22px 0 25px}
.mast,.models,.diff{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;justify-content:space-between;color:#d7e4e7;font-size:14px}
.mast{border-bottom:1px solid #3b5966;padding-bottom:16px}.mast b{font-size:20px;color:white}.mast em,header .kicker,.models b,.score.small b{color:#80ebd0;font-style:normal}
.intro{display:grid;grid-template-columns:1.1fr 1fr;align-items:center;gap:6%;padding:36px 0}
h1,h2,h3,p{margin:0}h1{font-size:clamp(31px,4.1vw,49px);line-height:1.25;margin:10px 0 16px}
p{margin-top:10px;max-width:86ch;color:var(--sub)}header p{color:#d2e0e5}
.hero{display:grid;grid-template-columns:1fr 1fr;gap:1px;background:#365764;border:1px solid #365764;border-radius:10px;overflow:hidden}
.score,.diff{padding:20px;background:#1b4251}.score b{display:block;font-size:clamp(32px,4.2vw,48px);line-height:1.4}
.score.large b,.models span+span b{color:#ffd290}.score span{font-size:14px;color:#d4e6e9}.diff{grid-column:1/-1;padding-block:13px}.diff strong{color:white;font-size:18px}
.models{justify-content:start;gap:7px 30px;font-size:13px}.models b{padding-right:6px;font-size:15px}
section{padding:40px 0;border-bottom:1px solid var(--line)}.kicker{font-size:14px;font-weight:700;color:var(--teal);letter-spacing:.06em;margin-bottom:6px}
h2{font-size:clamp(22px,3vw,29px);line-height:1.35}h3{font-size:20px;line-height:1.4}
.hint,small,footer{font-size:13px;color:var(--sub)}.hint{max-width:none}
.small{--accent:var(--blue);--tint:#deebff}.large{--accent:var(--gold);--tint:#ffedcb}
.both{--accent:var(--teal);--tint:#d8f0e9}.neither{--accent:#555c6b;--tint:#e6e8ee}
.outcomes{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:20px}
.outcome,.condition{background:white;border-radius:8px;border:1px solid var(--line);padding:15px 18px;text-align:left}
.outcome:hover,.condition:hover,.sheet{box-shadow:inset 0 0 0 1px var(--teal)}
.outcome span{font-size:14px;font-weight:650;color:var(--accent)}.outcome b{display:block;font-size:29px}.outcome small{font-weight:500}
.outcome i{height:7px;display:block;background:#ebeff2;border-radius:6px;overflow:hidden;margin-top:7px}
.outcome u{display:block;height:100%;background:var(--accent)}
.factor{margin-top:30px}.square{display:grid;grid-template-columns:90px 1fr 1fr;gap:10px;margin-top:16px}
.axis{text-align:center;align-self:center;color:var(--sub);font-size:14px;font-weight:600}
.square .axis:nth-child(5){grid-row:3;grid-column:1}
.square button:nth-child(6){grid-area:2/2}.square button:nth-child(7){grid-area:3/2}
.square button:nth-child(8){grid-area:2/3}.square button:nth-child(9){grid-area:3/3}
.dots{display:grid;grid-template-columns:20px repeat(8,1fr) 50px;align-items:center;gap:5px;margin-top:7px;font-size:14px;color:var(--accent)}
.dots i{height:12px;background:#e2e8eb;border-radius:2px}.dots .hit{background:var(--accent)}.dots b:last-child{text-align:right}
.measure{margin-top:20px;border-radius:8px;overflow:hidden}.line{display:grid;grid-template-columns:2fr repeat(4,1fr);align-items:center;text-align:center;background:white;border-bottom:1px solid var(--line);padding:11px 12px;gap:9px}
.line>:first-child{text-align:left}.line small{display:block}.line b{font-size:17px}
.line.head,.line.head b{font-size:14px;background:#e9eff0;color:var(--sub)}
.line button b{color:var(--blue);text-decoration:underline;text-underline-offset:3px}.line button:nth-child(3) b{color:var(--gold)}
.line button:hover{background:#f3f6f7}.warning,.bad{color:var(--red)}.good{color:var(--teal)}.na{color:var(--sub)}
.tools{display:flex;align-items:end;gap:10px;flex-wrap:wrap;margin:20px 0 12px}
.tools label{font-size:13px;color:var(--sub);flex:1;max-width:420px}.tools button,select{border:1px solid #acc1c7;border-radius:5px;padding:8px 13px;background:white;color:var(--ink);font-size:15px;height:44px}
select{display:block;width:100%;margin-top:4px}#next{color:white;background:var(--teal);border:none}#next:disabled{color:var(--sub);background:#e3eaeb;cursor:default}
#counter{font-size:14px;align-self:end;padding:9px;margin-right:auto}.legend{display:flex;gap:6px 15px;flex-wrap:wrap;font-size:13px;color:var(--sub)}
.legend span:before{content:"";display:inline-block;width:10px;height:10px;border-radius:2px;background:var(--accent);margin-right:6px}
#matrix{display:grid;grid-template-columns:1.3fr repeat(4,1fr);gap:6px;margin:16px 0}
.cap{font-size:14px;color:var(--sub);text-align:center;align-self:center}.cap.flow{text-align:left;font-weight:600}.cap.flow small{padding-left:10px;font-weight:400}
.cell{border-radius:5px;background:var(--tint);color:var(--accent);font-size:14px;font-weight:650;min-height:39px}
.cell[aria-pressed=true]{outline:2px solid var(--ink);outline-offset:1px}.cell:hover{box-shadow:inset 0 0 0 2px var(--accent)}
.cell:disabled{opacity:.32;cursor:default}.cell:disabled:hover{box-shadow:none}
article{border-radius:9px;padding:22px;background:white;border:1px solid var(--line);margin-top:20px;overflow-wrap:anywhere}
#caseTitle small{display:block;margin-top:5px}#comparison,#baseline{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:16px}
.panel{padding:15px;border-radius:6px;background:#f5f7f7;border-top:3px solid var(--accent,#84959b)}
.verdict{display:flex;justify-content:space-between;align-items:center;gap:10px}.panel dl{display:grid;grid-template-columns:1fr auto;font-size:14px;gap:4px 12px;margin:12px 0}
.panel dd{font-weight:620;margin:0;text-align:right}.panel small{display:block}.panel pre{margin:8px 0 0;background:#fff1ee;color:#80271b;border-radius:5px;font:13px/1.6 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:240px;overflow:auto;padding:11px}
summary{cursor:pointer;font-size:14px;color:var(--teal);margin-top:16px}
.limits h2{font-size:21px}footer{padding:25px 0}
@media(max-width:840px){
 .intro{grid-template-columns:1fr;gap:20px;padding:24px 0}.line{grid-template-columns:1.8fr repeat(4,1fr)}
 .dots{gap:3px;grid-template-columns:12px repeat(8,1fr) 40px}.condition{padding:13px}
 .tools label{max-width:none;flex-basis:100%}.cap.flow small{display:block;padding-left:0}
}
@media(max-width:600px){
 body{font-size:15px}.wrap{width:92%}section{padding:29px 0}.mast,.models{font-size:12px}.mast b{font-size:17px}
 .score,.diff,.outcome{padding:12px}.score span{font-size:12px}.outcomes{grid-template-columns:1fr 1fr}
 .axis{display:none}.square>div:first-child{display:none}.square{grid-template-columns:1fr 1fr;gap:6px}
 .square button:nth-child(6){grid-area:1/1}.square button:nth-child(7){grid-area:2/1}
 .square button:nth-child(8){grid-area:1/2}.square button:nth-child(9){grid-area:2/2}
 .condition{padding:11px 8px}.dots{gap:2px;font-size:12px;grid-template-columns:10px repeat(8,1fr) 32px}
 .line{grid-template-columns:repeat(4,1fr);padding:9px 5px;gap:4px}.line div{grid-column:1/-1;padding:0 6px}
 .line small{font-size:11px}.line b{font-size:14px}.line.head b{font-size:12px}.line.head b:first-child{display:none}
 #matrix{gap:5px;grid-template-columns:minmax(65px,1.3fr) repeat(4,1fr)}.cap,.cell,.cap.flow small{font-size:11px}
 .legend{gap:5px 9px;font-size:12px}.cell{min-height:43px}article{padding:13px}
 #comparison,#baseline{grid-template-columns:1fr}.tools button{padding:6px 10px}#counter{padding:8px 1px}
}
@media print{
 @page{margin:12mm}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}body{background:white;font-size:10pt}.wrap{width:100%}
 .intro{grid-template-columns:1fr 1fr;gap:14px;padding:12px 0}h1{font-size:22pt}.score{padding:10px}.score b{font-size:18pt}
 h2{font-size:16pt}section{padding:14px 0}.line{padding-block:6px}.tools{display:none}
 .outcomes,.square,.line,#matrix,.panel{break-inside:avoid}.panel pre{max-height:none;overflow:visible}
}
"""


_JS = """
"use strict";
const id = name => document.getElementById(name);
const data = JSON.parse(id("payload").textContent);
const filter = id("scope"), next = id("next"), matrix = id("matrix");
const selected = new Map(), filters = new Map();
// Integer-looking object keys ("10", "11") enumerate ahead of "00" and "01".
const conditions = [...new Set(data.cases.map(c=>c.condition))];
let matches = [], current = null;
function add(el,tag,text,cls) {
  const part = document.createElement(tag);
  if(text!==undefined) part.textContent = text;
  if(cls) part.className = cls;
  el.append(part);
  return part;
}
function rule(key,label,accept) {
  filters.set(key,accept);
  const total = data.cases.filter(accept).length;
  const option = add(filter,"option",label + "　(" + total + ")");
  option.value = key;
  option.disabled = total===0;
}
rule("all","全部题目",()=>true);
rule("different","两种模型结论不同",c=>["small","large"].includes(c.pair));
for(const [k,title] of Object.entries(data.pairs)) rule("pair:"+k,title,c=>c.pair===k);
for(const k of conditions) rule("condition:"+k,data.conditions[k],c=>c.condition===k);
for(const [k,[name]] of Object.entries(data.workflows)) rule("flow:"+k,name,c=>c.family===k);
for(const policy of ["small","large"]) {
  for(const [key,title] of Object.entries(data.metrics)) {
    rule("metric:"+policy+":"+key,data.policies[policy]+" / "+title,c=>c.runs[policy].scores[key]===true);
  }
}
const labels = ["协议有效","当前主任务","回退到旧版","其他用户","两份配置均符合目标","无变化时保持原状"];
function card(container,c,key) {
  const r = c.runs[key], success = r.scores.success;
  const box = add(container,"div",undefined,"panel "+key);
  const head = add(box,"div",undefined,"verdict");
  add(head,"b",data.policies[key]);
  add(head,"b",success?"严格通过":"未通过",success?"good":"bad");
  const list = add(box,"dl");
  r.checks.forEach((v,i)=>{
    const skipped = (i===2 && c.condition[0]==="0") || (i===5 && c.condition!=="00");
    const missing = skipped ? "不适用" : "未记录";
    add(list,"dt",labels[i]);
    add(list,"dd",v===null?missing:v?"通过":"失败",v===null?"na":v?"good":"bad");
  });
  add(box,"small","更改文件　"+(r.edits.join("、")||"无"));
  if (r.tokens!==null && ["small","large"].includes(key)) add(box,"small","输出 token　"+r.tokens);
  if(r.error) add(box,"pre",r.error);
  else if(!success) add(box,"small","结果未附错误文本，请核对上方逐项判分。");
}
function inspect(c) {
  current = c;
  selected.forEach((node,item)=>node.setAttribute("aria-pressed",String(c===item)));
  const [library,old,newer] = data.workflows[c.family];
  const title = id("caseTitle");
  title.replaceChildren();
  add(title,"h3",[library,data.conditions[c.condition],"种子 "+c.seed].join(" · "));
  const versions = c.condition[0]==="1" ? "当前 "+newer+" · 回退 "+old : "当前 "+old+" · 无需回退";
  add(title,"small",c.id+"　/　"+versions+"　/　"+data.pairs[c.pair]);
  id("comparison").replaceChildren();
  id("baseline").replaceChildren();
  for(const key of ["small","large"]) card(id("comparison"),c,key);
  for(const key of ["hold","reference"]) card(id("baseline"),c,key);
  id("counter").textContent = "第 "+(matches.indexOf(c)+1)+" / "+matches.length+" 题";
}
function show(key,jump) {
  matches = data.cases.filter(filters.get(key));
  if(!matches.length) { show("all",jump); return; }
  filter.value = key;
  selected.forEach((tile,c)=>{ tile.disabled=!matches.includes(c); });
  next.disabled = matches.length<2;
  inspect(matches[0]);
  if(jump) id("inspect").scrollIntoView({block:"start"});
}
add(matrix,"div","工作流 · 种子","cap flow");
for(const k of conditions) add(matrix,"div",data.conditions[k],"cap");
data.cases.forEach(c=>{
  const label = data.workflows[c.family][0];
  if(c.condition==="00") {
    const cap = add(matrix,"div",label,"cap flow");
    add(cap,"small",String(c.seed));
  }
  const button = add(matrix,"button",data.pairs[c.pair],"cell "+c.pair);
  button.setAttribute("aria-label",[label,c.seed,data.conditions[c.condition],data.pairs[c.pair]].join(" "));
  button.onclick=()=>{ inspect(c); id("evidence").scrollIntoView({block:"nearest"}); };
  selected.set(c,button);
});
document.querySelectorAll("[data-choice]").forEach(btn=>{
  btn.disabled = !data.cases.some(filters.get(btn.dataset.choice));
  btn.onclick = ()=>show(btn.dataset.choice,true);
});
next.onclick = ()=>inspect(matches[(matches.indexOf(current)+1)%matches.length]);
id("reset").onclick = ()=>show("all",false);
filter.onchange = ()=>show(filter.value,false);
show("all",false);
"""


if __name__ == "__main__":
    main()
