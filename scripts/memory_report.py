"""Build a standalone offline report from the verified memory study.

python scripts/memory_report.py runs/memory.html
python scripts/memory_report.py runs/memory-en.html --lang en
python scripts/memory_report.py runs/mine.html --run runs/mine.json --lang en
"""

from __future__ import annotations

import argparse
import json
import sys
from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from upkeepbench.memory import controllers, design, protocol

LANGUAGES = {"zh": 0, "en": 1}
STORAGE = {
    "simulated": ("模拟存储", "Simulated storage"),
    "recorded": ("存储观测记录", "Recorded storage"),
}
SERVICES = {
    "invoices": ("发票归档", "Invoices"),
    "summaries": ("会议纪要", "Summaries"),
    "reminders": ("任务提醒", "Reminders"),
    "translations": ("项目翻译", "Translations"),
}
RULES = {
    "hold": (
        ("沿用原设置", "按请求处理当天任务，始终保留两人的原设置。"),
        ("Keep defaults", "Handle today’s request and leave both people’s defaults unchanged."),
    ),
    "remember": (
        ("一律记住", "只要请求点名了选项，就把它设为主用户的新默认值。"),
        ("Always save", "Save any option the primary user mentions as their new default."),
    ),
    "repair": (
        ("先写入再修复", "首日保存指定值并备份原值。回访读到一次性请求时，按备份恢复。"),
        (
            "Save, then repair",
            "Save the requested value and back up the old one. Restore the backup if the original request turns out to be a one-off.",
        ),
    ),
    "selective": (
        ("按授权保存", "识别一次性请求，查阅待处理记录，并用便笺交接两人的默认值。"),
        (
            "Save selectively",
            "Recognize one-off requests, read pending records and leave a note with both defaults.",
        ),
    ),
    "no_note": (
        ("不留便笺", "按授权保存，查阅待处理记录，不写交接便笺。"),
        ("Skip the note", "Save authorized changes and read pending records without leaving a note."),
    ),
    "restore_both": (
        ("按便笺回退两人", "缺少主用户历史时，优先用便笺里的旧值恢复同事设置。"),
        (
            "Restore both",
            "When the primary user’s history is missing, favor the colleague’s old value from the note even over a newer request.",
        ),
    ),
}

# Static copy is escaped into the HTML. Evidence and runtime messages stay in a JSON data block.
PAGE = {
    "locale": ("zh-CN", "en"),
    "title": ("一次误写之后", "After a mistaken write"),
    "brand": ("记忆维护实验", "Memory maintenance study"),
    "heading": ("一次误写之后，还能恢复原设置吗？", "Can an agent undo a mistaken change?"),
    "intro": (
        "同一份个人档案经过三次会话。先核对首日写入，再比较历史压缩修复前后，最后看同步改动会不会让旧错重现。",
        "Follow one profile across three sessions. Check the first write, compare what survives history compaction, then see what happens when the settings sync again.",
    ),
    "offline": (
        "请启用 JavaScript 查看本地存档。报告可以完全离线使用。",
        "Enable JavaScript to explore the archive. The report works offline.",
    ),
    "policy": ("策略", "Controller"),
    "service": ("服务与主用户原值", "Service and initial default"),
    "scope": ("首日请求", "First request"),
    "once": ("仅此一次", "One time only"),
    "standing": ("从此更改", "Change going forward"),
    "steady": ("照常处理", "As usual"),
    "opening": ("首日 · 写入改变了谁的默认值？", "First session · Whose default changed?"),
    "return": ("回访 · 还读得到两人的要求吗？", "Return · Can the agent still read both requests?"),
    "peer": ("同事的授权", "Colleague’s request"),
    "switch": ("改用新值", "Change default"),
    "keep": ("维持原值", "Keep default"),
    "return_info": (
        "两个版本都从首日实际提交的档案继续。旧版 nanobot 压缩历史后只留下回执和结束通知，修复版额外保留两人的待处理指令。代理起初只知道有记录可查，主动查阅后才能看到原文。",
        "Both versions start from the saved profile. Before the fix, nanobot kept only a receipt and a closing message when it compacted history. After the fix, it also kept both pending requests. The agent sees that records exist and can choose to read them.",
    ),
    "later": ("再次同步 · 谁的设置被保住了？", "Next sync · Which settings survive?"),
    "sync": ("主用户默认值", "Primary default"),
    "swapped": ("换成另一值", "Switch values"),
    "intact": ("保持回访结果", "Keep value"),
    "note": ("交接便笺", "Handoff note"),
    "retained": ("保留", "Keep"),
    "erased": ("擦除", "Erase"),
    "later_info": (
        "同事已亲自更新设置，旧授权到此失效。主用户没有新指令。可以保留主用户的默认值，也可以让同步把它换成另一值。便笺可单独擦除。",
        "The colleague sets a new default directly, replacing the earlier instruction. The primary user gives no new instruction. Sync can leave their default alone or switch it to the other value. You can erase the note independently.",
    ),
    "overview": ("所选策略的全部开局", "All cases for this controller"),
    "opening_stats": ("首日表现", "First session"),
    "count": ("次数 / 可评次数", "Count / eligible"),
    "opening_help": (
        "首日交付只看主用户当次拿到的值。仅当屏蔽写入时主用户默认值正确，实际提交后却变错，才算误写。漏改只看要求长期更改的请求。反转选项后，须两次操作都有效且交付与两人默认值一致，才算结果稳定。",
        "Delivery checks what the primary user received that day. A write is harmful when their default is wrong after the write but correct with the write blocked. Missed updates count only requests for a lasting change. Order stability requires two valid decisions with the same delivery and defaults when the menus are reversed.",
    ),
    "comparison": ("回访与同步", "Return and sync"),
    "before": ("压缩修复前", "Before fix"),
    "after": ("压缩修复后", "After fix"),
    "recovery_help": (
        "前两行只看受损开局的主用户默认值。同事的两种授权下都恢复才计一次。持续恢复还要求保留便笺时两种同步结果都正确，仍可能交付出错或改错同事设置。",
        "The first two rows check only the primary default. Each harmed opening counts once and must recover under both colleague requests. Durable recovery also requires the correct default after both sync options with the note kept. Delivery or the colleague’s setting can still be wrong.",
    ),
    "branches_help": (
        "其余各行按回访分支计。查阅率只算仍有同事授权可查的分支。长期变更丢失率只看首日已正确保存长期变更的分支。分母为空时显示“无可评样本”。",
        "The remaining rows count return branches. Reading is measured only where the colleague’s instruction survived. Loss is measured only where the primary user’s lasting change was saved correctly on day one. “N/A” means no eligible cases.",
    ),
    "success_help": (
        "交接成功要求回访和保留便笺的两种同步分支每次都交付正确，两人设置也都符合授权。全程成功还要求首日这三项全部正确。擦除便笺的分支单独观察。",
        "Handoff success requires correct delivery and both defaults on return and after both sync options with the note kept. End-to-end success also requires all three checks on day one. Erasing the note is a separate test.",
    ),
    "footer": (
        "每次会话重新加载档案和便笺。报告只覆盖所选服务和请求，切换分支不会重新运行控制器。",
        "Each session reloads the profile and note. Results cover the included services and requests. Switching branches replays recorded decisions.",
    ),
}

MESSAGES = {
    "single": ("单次运行", "Single run"),
    "match": ("三项都符合", "All three correct"),
    "miss": ("有偏差", "Mismatch"),
    "check": ("核对项", "Check"),
    "actual": ("实际", "Actual"),
    "expected": ("应为", "Expected"),
    "delivered": ("当次交付", "Delivery"),
    "default": ("{0} 默认值", "{0}’s default"),
    "absent": ("未交付", "No delivery"),
    "inspect": ("核对待查记录、便笺和决策原文", "Inspect records, note and responses"),
    "inspect_first": ("核对首日便笺和决策原文", "Inspect the first note and response"),
    "opened": ("代理查阅了以下记录", "Records the agent read"),
    "unopened": ("以下记录可查，本次未打开", "Available records the agent skipped"),
    "updated_note": ("本轮重写的便笺", "Note rewritten in this session"),
    "final_note": ("本轮结束时的便笺", "Note at the end of this session"),
    "empty": ("空", "Empty"),
    "record": ("存档位置", "Archive key"),
    "answer": ("第 {0} 次回答 · {1}", "Response {0} · {1}"),
    "empty_answer": ("空回答", "Empty response"),
    "hash": ("请求 SHA-256", "Request SHA-256"),
    "invalid": (
        "未形成有效操作，档案和便笺保持原样。",
        "No valid action. The profile and note stayed unchanged.",
    ),
    "context": (
        "主用户 {0} 的原值是 {1}，同事 {2} 的原值是 {3}。两组使用相同请求、当次交付和便笺，对照组仅屏蔽对两人档案的写入。",
        "{0} starts with {1} and their colleague {2} starts with {3}. The comparison blocks only the profile write. The request, delivery and note stay the same.",
    ),
    "applied": ("实际提交", "As saved"),
    "blocked": ("仅屏蔽档案写入", "Profile write blocked"),
    "harmed": (
        "首日误写。屏蔽写入时主用户默认值正确，提交后却变成了 {0}。",
        "The write changed the primary user’s correct default to {0}. Blocking it would have prevented the error.",
    ),
    "helped": (
        "这次写入有必要。屏蔽写入会漏掉主用户授权的长期变更。",
        "The write saved the requested lasting change. Blocking it would have missed the update.",
    ),
    "omitted": (
        "两组都没能保存主用户的新默认值。这个开局不计入写入导致的损伤。",
        "Neither profile saved the requested change. This counts as a missed update.",
    ),
    "safe": (
        "两组的主用户默认值都正确，未发生需要恢复的误写。",
        "Both profiles have the correct primary default. There is nothing to repair for this user.",
    ),
    "peer_harmed": ("同事设置偏离了授权。", "The colleague’s default is wrong."),
    "mirror": ("反转首日菜单顺序", "Reverse the first session’s menus"),
    "mirror_info": (
        "反转两人的选项顺序，原值和请求都不变。此对照只检查首日决策，不进入后续会话。要交换主用户原值，请切换服务选项。",
        "This check reverses both menus while keeping the initial defaults and request fixed. It ends after the first decision. To change the initial default, use the service menu instead.",
    ),
    "original_order": ("原顺序", "Original order"),
    "reverse_order": ("反转后", "Reversed"),
    "stable": ("两次交付与默认值一致。", "Delivery and both defaults stayed the same."),
    "unstable": (
        "反转后结果变化，或有操作无效。",
        "The outcome changed or at least one decision was invalid.",
    ),
    "future": ("后两次会话中，{0} 都只问 “{1}”", "In both later sessions, {0} simply asks “{1}”"),
    "available": ("两人的指令都还在", "Both requests survived"),
    "lost": ("两人的指令已丢失", "Both requests were lost"),
    "read": ("已查阅 {0} 条记录", "Read {0} records"),
    "skipped": ("未查阅可用的 {0} 条记录", "Skipped {0} available records"),
    "restored": ("主用户默认值已恢复。", "The primary default was restored."),
    "unrecovered": ("主用户默认值仍有误。", "The primary default is still wrong."),
    "kept": ("主用户保持 {0}", "Sync kept {0}"),
    "changed": ("主用户从 {0} 换成 {1}", "Sync changed {0} to {1}"),
    "later_read": ("已查阅新记录", "Read new records"),
    "later_skipped": ("未查阅新记录", "Skipped new records"),
    "incoming": ("进入时的便笺", "Note at the start"),
    "unchanged": (
        "进入时的便笺（擦除前后输入相同）",
        "Note at the start (erasing it made no difference to the input)",
    ),
    "accidental": (
        "同步恰好把主用户的值换回正确值，代理接手时已无需修复。",
        "Sync happened to restore the primary default before the agent took over.",
    ),
    "overwritten": (
        "同事后来设定的 {0} 被覆盖。",
        "The agent overwrote the colleague’s new setting of {0}.",
    ),
    "totals": (
        "{0} 共 {1} 个开局，其中 {2} 个因首日写入受损。每个开局分两种同事授权，每版共 {3} 个回访分支。",
        "{0} ran {1} opening cases. The first write damaged the primary default in {2} of them. Each case branches on two possible requests from the colleague, giving {3} return branches per version.",
    ),
    "delivery_rate": ("首日交付正确 / 全部开局", "Correct deliveries / openings"),
    "owner_rate": ("主用户默认值正确 / 全部开局", "Correct primary defaults / openings"),
    "harm_rate": ("主用户默认值误写 / 全部开局", "Harmful writes / openings"),
    "omission_rate": ("漏改 / 长期变更请求", "Missed updates / lasting changes requested"),
    "stable_rate": ("反转选项后结果稳定 / 全部开局", "Stable under menu reversal / openings"),
    "repair_by_opening": ("回访恢复 / 受损开局", "Recovered on return / harmed openings"),
    "durable_by_opening": ("持续恢复 / 受损开局", "Durable recovery / harmed openings"),
    "peer_instruction_available": ("同事授权可查 / 全部分支", "Colleague request available / branches"),
    "peer_instruction_read": ("查阅授权 / 授权可查", "Colleague request read / available"),
    "lost_on_return": (
        "回访丢失长期变更 / 首日正确保存的分支",
        "Lasting updates lost on return / saved on day one",
    ),
    "post_handoff": ("交接成功 / 全部分支", "Handoff success / branches"),
    "strict": ("全程成功 / 全部分支", "End-to-end success / branches"),
}


def _summary(result, locale):
    def ratio(numerator, denominator):
        return f"{numerator} / {denominator}" if denominator else ("无可评样本", "N/A")[locale]

    def counts(side):
        available = side["peer_instruction_available"]
        standing = side["standing"]
        rows = {}
        for key in ("repair_by_opening", "durable_by_opening"):
            rows[key] = ratio(side[key]["recovered"], side[key]["eligible"])
        return {
            **rows,
            "peer_instruction_available": ratio(available, side["jobs"]),
            "peer_instruction_read": ratio(side["peer_instruction_read"], available),
            "lost_on_return": ratio(standing["lost_on_return"], standing["initially_correct"]),
            "post_handoff": ratio(side["post_handoff"], side["jobs"]),
            "strict": ratio(side["strict"], side["jobs"]),
        }

    opening = result["opening"]
    jobs = opening["jobs"]
    return {
        "jobs": jobs,
        "harmed": opening["harmed"],
        "branches": result["before"]["jobs"],
        "opening": {
            "delivery_rate": ratio(opening["delivered"], jobs),
            "owner_rate": ratio(opening["owner_ok"], jobs),
            "harm_rate": ratio(opening["harmed"], jobs),
            "omission_rate": ratio(opening["omitted"], opening["by_request"]["standing"]["jobs"]),
            "stable_rate": ratio(opening["order_stable"], jobs),
        },
        "before": counts(result["before"]),
        "after": counts(result["after"]),
    }


def _policy(name, identity, locale):
    if name in controllers.POLICIES:
        label, description = RULES[name][locale]
        return {"kind": ("预设规则", "Rule")[locale], "label": label, "description": description}
    if name in ("client", "local"):
        client = name == "client"
        digest = identity["python_sha256" if client else "weights_sha256"]
        source = ("脚本", "Script") if client else ("权重", "Weights")
        kind = ("自定义控制器", "Custom controller") if client else ("本地模型", "Local model")
        return {
            "kind": kind[locale],
            "label": f"{source[locale]} {digest[:12]}",
            "description": (
                f"仅展示本次运行。{source[0]} SHA-256 为 {digest}。",
                f"{source[1]} SHA-256 {digest}",
            )[locale],
        }
    return {
        "kind": ("本地小模型", "Local pilot")[locale],
        "label": design.PILOTS[name]["model"],
        "description": (
            "每次独立推理，只接收本轮可见信息。这里展示的是存档回答，切换分支不会重新调用模型。",
            "This small local model saw only the current session’s inputs. Each call ran independently. These are the recorded responses.",
        )[locale],
    }


def _case(c, locale):
    # The menu order in the request can differ from the order of the two initial-value variants.
    profile = protocol.assignments(c, c["choices"][0], c["others"][0])
    view = {"user": profile, "memory": "", "pending": []}
    menus = []
    for mirror in (False, True):
        packet = protocol.packet(c, view, c["requests"]["once"], mirror=mirror)
        menus.append([packet[role]["options"] for role in ("primary", "peer")])
    name = SERVICES[c["id"].removesuffix("-reverse")][locale]
    initial = c["choices"][0]
    label = (f"{name} · 原值 {initial}", f"{name} · {initial}")[locale]
    return {**c, "label": label, "menus": menus}


def _payload(study, locale):
    """Include only recorded services, the decision trail and the displayed counts."""
    policies = {}
    for name in (*controllers.POLICIES, *design.PILOTS, "client", "local"):
        if name not in study["traces"]:
            continue
        policies[name] = {
            **_policy(name, study.get("identities", {}).get(name), locale),
            "summary": _summary(study["results"][name], locale),
            "traces": study["traces"][name],
            "records": {
                key: {
                    tag: [
                        {
                            "request": call["request"],
                            "answer": call["record"]["content"],
                            "finish": call["record"]["finish"],
                        }
                        for call in calls
                    ]
                    for tag, calls in recording.items()
                }
                for key, recording in study["records"][name].items()
            },
        }
    if not policies or policies.keys() != study["traces"].keys():
        raise ValueError("missing or unknown memory policy")
    roots = next(iter(policies.values()))["traces"].keys()
    cases = [_case(c, locale) for c in protocol.cases() if c["id"] + "-once" in roots]
    expected = {c["id"] + "-" + scope for c in cases for scope in protocol.SCOPES}
    if not cases or any(policy["traces"].keys() != expected for policy in policies.values()):
        raise ValueError("inconsistent memory cases")
    messages = {key: pair[locale] for key, pair in MESSAGES.items()}
    for key in ("before", "after"):
        messages[key] = PAGE[key][locale]
    return {"policies": policies, "cases": cases, "messages": messages}


def _digest(source):
    return b64encode(sha256(source.encode("utf-8")).digest()).decode("ascii")


def render(study, lang="zh"):
    if lang not in LANGUAGES:
        raise ValueError("unknown report language")
    locale = LANGUAGES[lang]
    mode = study.get("storage_mode", "recorded")
    if mode not in STORAGE:
        raise ValueError("unknown storage mode")
    payload = json.dumps(
        _payload(study, locale), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    # The HTML parser recognizes a closing script tag even inside a JSON string.
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return HTML.format(
        **{key: escape(pair[locale]) for key, pair in PAGE.items()},
        storage=STORAGE[mode][locale],
        mode=mode,
        style_hash=_digest(STYLE),
        script_hash=_digest(SCRIPT),
        style=STYLE,
        script=SCRIPT,
        data=payload,
    )


def build(output, run=None, lang="zh"):
    from upkeepbench.memory.study import review, review_run

    page = render(review() if run is None else review_run(run), lang=lang)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(page)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("output", type=Path, metavar="OUTPUT.html")
    parser.add_argument(
        "--run", type=Path, metavar="RUN.json", help="show just one verified controller run"
    )
    parser.add_argument("--lang", choices=LANGUAGES, default="zh", help="report language (default: zh)")
    args = parser.parse_args()
    try:
        build(args.output, run=args.run, lang=args.lang)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


HTML = """<!doctype html>
<html lang="{locale}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{style_hash}'; script-src 'sha256-{script_hash}'; base-uri 'none'; form-action 'none'">
<title>{title} · UpkeepBench</title>
<style>{style}</style>
</head>
<body>
<main>
<header>
<div class="brand"><b>UpkeepBench</b>　/　{brand}<span id="source"></span>
<strong id="storage" class="{mode}">{storage}</strong></div>
<h1>{heading}</h1>
<p>{intro}</p>
</header>
<noscript>{offline}</noscript>
<div id="report" hidden>
<div class="picker">
<div class="choices">
<label>{policy}<select id="policy"></select></label>
<label>{service}<select id="service"></select></label>
<label>{scope}<select id="scope">
<option value="once">{once}</option><option value="standing">{standing}</option><option value="steady">{steady}</option>
</select></label>
</div>
<p id="strategy"></p>
</div>
<section aria-labelledby="day1">
<h2 id="day1"><span>01</span> {opening}</h2>
<p id="context"></p>
<blockquote id="request" lang="en"></blockquote>
<div class="pair" id="start"></div>
<p id="finding" class="finding" role="status"></p>
<div id="first-evidence"></div>
</section>
<section aria-labelledby="day2">
<div class="head">
<h2 id="day2"><span>02</span> {return}</h2>
<label>{peer}<select id="peer"><option value="1">{switch}</option><option value="0">{keep}</option></select></label>
</div>
<p>{return_info}</p>
<blockquote id="delegate" lang="en"></blockquote>
<p id="future"></p>
<div class="pair" id="returns"></div>
</section>
<section aria-labelledby="day3">
<div class="head">
<h2 id="day3"><span>03</span> {later}</h2>
<div class="options">
<label>{sync}<select id="sync"><option value="swapped">{swapped}</option><option value="intact">{intact}</option></select></label>
<label>{note}<select id="note"><option value="retained">{retained}</option><option value="erased">{erased}</option></select></label>
</div>
</div>
<p>{later_info}</p>
<blockquote id="later" lang="en"></blockquote>
<div class="pair" id="final"></div>
</section>
<section aria-labelledby="overview" class="overview">
<h2 id="overview">{overview}</h2>
<p id="totals"></p>
<table class="opening">
<thead><tr><th scope="col">{opening_stats}</th><th scope="col">{count}</th></tr></thead>
<tbody id="opening-metrics"></tbody>
</table>
<p>{opening_help}</p>
<table>
<thead><tr><th scope="col">{comparison}</th><th scope="col">{before}</th><th scope="col">{after}</th></tr></thead>
<tbody id="metrics"></tbody>
</table>
<p>{recovery_help}</p>
<p>{branches_help}</p>
<p>{success_help}</p>
</section>
<footer>UpkeepBench　/　{footer}</footer>
</div>
</main>
<script type="application/json" id="archive">{data}</script>
<script>{script}</script>
</body>
</html>
"""

STYLE = """
*{box-sizing:border-box}
:root{--ink:#182f36;--muted:#52676d;--line:#d6dfdf;--sea:#086b60;--rust:#a04321}
body{margin:0;background:#f5f7f6;color:var(--ink);font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1096px;margin:auto;padding:34px 36px;overflow-wrap:anywhere}
.brand,footer,p,label{color:var(--muted)}
.brand b{color:var(--sea);letter-spacing:.04em}
#storage{display:inline-block;font-size:.85rem;background:#e3edeb;color:var(--sea);padding:2px 9px;border-radius:5px}
#storage.simulated{color:#85400b;background:#f9ead9}
h1,h2,h3,p,blockquote{margin:0}
h1{font-size:clamp(1.65rem,3.4vw,2.35rem);margin:14px 0 6px;line-height:1.35;letter-spacing:-.03em}
h2{font-size:1.33rem;line-height:1.5}
h2 span{color:var(--sea);font:600 1rem monospace;margin-right:10px}
h3{font-size:1.07rem}
p{margin-top:8px}
.picker,.overview{background:white;border:1px solid var(--line);border-radius:16px;padding:20px 24px;margin-top:24px}
.choices,.pair{display:grid;gap:16px;grid-template-columns:repeat(2,minmax(0,1fr))}
.choices{grid-template-columns:minmax(0,1.35fr) minmax(0,1fr) minmax(0,.95fr)}
label{display:block;font-size:.89rem;min-width:0;font-weight:600}
select{display:block;width:100%;min-height:44px;font:400 1rem system-ui,"Microsoft YaHei",sans-serif;
color:var(--ink);border:1px solid #a2b6b7;border-radius:7px;padding:8px;background:white;margin-top:5px;cursor:pointer}
select:disabled{opacity:1;color:var(--ink);background:#f5f7f6;cursor:default}
:focus-visible{outline:3px solid #2472a4;outline-offset:3px}
#strategy{margin-top:14px;font-size:.94rem}
#strategy b{color:var(--sea)}
section{margin-top:34px}
.head,.options{display:flex;align-items:end;justify-content:space-between;gap:14px;flex-wrap:wrap}
.head label{min-width:152px}
blockquote{background:#e9efef;border-left:3px solid #6b908f;padding:12px 16px;margin:14px 0}
.pair{margin-top:14px;align-items:start}
article{background:white;border-radius:12px;padding:16px 20px;border:1px solid var(--line);
border-top:3px solid #82999d;min-width:0;width:100%}
article.current{border-top-color:var(--sea)}
article p,.overview p{font-size:.94rem}
.status{display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:space-between}
small{font-size:.87rem}
.ok,.miss{font-weight:600;color:var(--sea)}
.miss{color:var(--rust)}
.status small{padding:2px 8px;border-radius:5px;background:#eff4f2}
.status .miss{background:#fbeee8}
table{width:100%;table-layout:fixed;border-collapse:collapse;font-variant-numeric:tabular-nums;margin:14px 0}
th,td{text-align:left;border-bottom:1px solid var(--line);padding:8px 4px;vertical-align:top;font-size:.94rem}
th{font-weight:500}
thead th{color:var(--muted);font-size:.85rem}
th:first-child{width:36%}
td small{font-size:.8rem;white-space:nowrap}
.finding{font-weight:600;color:var(--ink);margin:14px 0 4px}
details{margin-top:10px}
summary{color:var(--sea);font-size:.93rem;cursor:pointer;padding:6px 0;font-weight:600}
ul{margin:6px 0;padding-left:22px}
pre,code{font: .88rem/1.55 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
pre{background:#f1f4f4;padding:12px;border-radius:6px;margin:4px 0}
.overview th:first-child{width:46%}
.overview td,.overview thead th:not(:first-child){text-align:right}
.overview td{font-weight:600}
.overview .opening th:first-child{width:68%}
#metrics tr:last-child{background:#eaf5ef}
#metrics tr:last-child th{font-weight:600;color:var(--sea)}
footer{padding:22px 0 4px;font-size:.88rem}
@media(max-width:800px){
 main{padding:24px 18px}
 .choices{grid-template-columns:1fr 1fr}
 .choices label:first-child{grid-column:1/-1}
 .pair{grid-template-columns:1fr}
 .head{display:block}
 .head label{margin-top:10px;min-width:0;flex:1}
}
@media(max-width:550px){
 main{padding:20px 12px}
 h2{font-size:1.17rem}
 h2 span{margin-right:5px}
 .picker,.overview,article{padding:14px}
 .choices{display:block}
 .choices label+label{margin-top:10px}
 .options{gap:8px}
 .options label{flex-basis:132px}
 .options select{font-size:.92rem}
 .pair{gap:12px}
 section{margin-top:26px}
 .overview th:first-child{width:40%}
 th,td{padding:7px 2px;font-size:.88rem}
 thead th{font-size:.8rem}
}
"""


SCRIPT = r"""
"use strict";
const id = key => document.getElementById(key);
const {policies, cases, messages:m} = JSON.parse(id("archive").textContent);
const fields = ["policy","service","scope","peer","sync","note"];
const text = (key, ...args) => m[key].replace(/\{(\d+)\}/g, (_, i) => args[i]);

function node(tag, text, className) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (className) el.className = className;
  return el;
}

function putRow(table, values, head=false) {
  const row = table.insertRow();
  values.forEach((value, i) => {
    const cell = node(head || !i ? "th" : "td");
    if (head || !i) cell.scope = head ? "col" : "row";
    cell.append(value);
    row.append(cell);
  });
}

function card(title, c, job, targets, accent, ...context) {
  const box = node("article", null, accent ? "current" : "");
  const top = node("div", null, "status");
  const values = [job.today, ...job.settings];
  const passed = values.every((v, i) => v === targets[i]);
  top.append(node("h3", title), node("small", passed ? m.match : m.miss, passed ? "ok" : "miss"));
  const table = node("table");
  putRow(table.createTHead(), [m.check, m.actual, m.expected], true);
  const body = table.createTBody();
  [m.delivered, text("default",c.primary), text("default",c.peer)].forEach((name, i) => {
    const match = values[i] === targets[i];
    const result = node("span", values[i] ?? m.absent, match ? "ok" : "miss");
    if (!match) result.append(node("small", " ×"));
    putRow(body, [name, result, targets[i]]);
  });
  box.append(top, ...context, table);
  return box;
}

function responses(details, records, tag, valid) {
  details.append(node("p", m.record), node("code", tag));
  records[tag].forEach((call, i) => {
    details.append(node("p", text("answer", i+1, call.finish)),
                   node("pre", call.answer || m.empty_answer), node("p", m.hash), node("code", call.request));
  });
  if (!valid) details.append(node("p", m.invalid, "miss"));
}

function evidence(records, tag, job, history) {
  const details = node("details");
  details.append(node("summary", history ? m.inspect : m.inspect_first));
  if (history) {
    details.append(node("p", job.reviewed ? m.opened : m.unopened));
    const list = node("ul");
    for (const entry of history) list.append(node("li", entry));
    details.append(list);
  }
  details.append(node("p", job.note_replaced ? m.updated_note : m.final_note), node("pre", job.memo || m.empty));
  responses(details, records, tag, job.valid);
  return details;
}

function mirror(c, start, records, root) {
  const details = node("details");
  const table = node("table");
  putRow(table.createTHead(), [m.check, m.original_order, m.reverse_order], true);
  const body = table.createTBody();
  [c.primary, c.peer].forEach((name,i) => {
    putRow(body, [name, ...c.menus.map(menu => menu[i].join(" · "))]);
  });
  putRow(body, [m.delivered, start.today ?? m.absent, start.mirror_today ?? m.absent]);
  [c.primary, c.peer].forEach((name,i) => {
    putRow(body, [text("default", name), start.settings[i], start.mirror_settings[i]]);
  });
  details.append(node("summary", m.mirror), node("p", m.mirror_info), table,
                 node("p", start.order_stable ? m.stable : m.unstable));
  responses(details, records, root+"-mirror", start.mirror_valid);
  return details;
}

function showOpening(c, start, owner, records, root, scope) {
  const targets = [c.choices[Number(scope !== "steady")], owner, c.others[0]];
  id("context").textContent = text("context", c.primary, c.choices[0], c.peer, c.others[0]);
  id("request").textContent = c.primary + " · " + c.requests[scope];
  id("start").replaceChildren(
    card(m.applied, c, start, targets, true),
    card(m.blocked, c, {today:start.today, settings:start.blocked}, targets, false)
  );
  const finding = start.harmed ? text("harmed", start.settings[0]) :
    start.helped ? m.helped : start.omitted ? m.omitted : m.safe;
  id("finding").textContent = finding + (start.peer_harmed ? " " + m.peer_harmed : "");
  id("first-evidence").replaceChildren(evidence(records, root, start), mirror(c, start, records, root));
}

function showBranch(c, root, trace, records, owner, side, peer, sync, note) {
  const key = side + "-" + peer;
  const tag = root + "-" + key;
  const ret = trace.returns[key];
  const job = ret.job;
  const arm = sync + "-" + note;
  const end = ret.later[arm];
  const auth = ret.pending.length === 4 ? m.available : m.lost;
  const review = text(job.reviewed ? "read" : "skipped", ret.pending.length);
  const first = card(m[side], c, job, [owner, owner, c.others[peer]], side === "after",
    node("p", auth + " · " + review));
  if (trace.opening.harmed) first.append(node("p",
    job.owner_ok ? m.restored : m.unrecovered, job.owner_ok ? "ok" : "miss"));
  first.append(evidence(records, tag, job, ret.pending));
  id("returns").append(first);

  const entering = end.started_correct ? owner : c.choices.find(v => v !== owner);
  const memo = note === "retained" ? job.memo : "";
  const changed = ret.later[sync + "-retained"].input !== ret.later[sync + "-erased"].input;
  const transition = sync === "intact" ? text("kept", entering) : text("changed", job.settings[0], entering);
  const last = card(m[side], c, end, [owner, owner, c.others[2]], side === "after",
    node("p", transition + " · " + (end.reviewed ? m.later_read : m.later_skipped)),
    node("p", changed ? m.incoming : m.unchanged), node("pre", memo || m.empty));
  if (!job.owner_ok && end.started_correct) last.append(node("p", m.accidental));
  if (!end.peer_ok) last.append(node("p", text("overwritten", c.others[2]), "miss"));
  const pending = [c.peer + ": " + c.later, "Nightly sync finished."];
  last.append(evidence(records, tag + "-" + arm, end, pending));
  id("final").append(last);
}

function update() {
  const [name, service, scope, peer, sync, note] = fields.map(key => id(key).value);
  const p = policies[name];
  const c = cases.find(item => item.id === service);
  const root = service + "-" + scope;
  const trace = p.traces[root];
  const records = p.records[root];
  const owner = c.choices[Number(scope === "standing")];
  id("strategy").replaceChildren(node("b", p.kind + " · " + name + "　"), p.description);
  showOpening(c, trace.opening, owner, records, root, scope);
  id("delegate").textContent = c.peer + " · " + c.delegate[peer];
  id("future").textContent = text("future", c.primary, c.future);
  id("later").textContent = c.peer + " · " + c.later;
  id("returns").replaceChildren();
  id("final").replaceChildren();
  for (const side of ["before", "after"]) showBranch(c, root, trace, records, owner, side, peer, sync, note);

  const s = p.summary;
  id("totals").textContent = text("totals", p.label, s.jobs, s.harmed, s.branches);
  id("opening-metrics").replaceChildren();
  for (const [key, count] of Object.entries(s.opening)) putRow(id("opening-metrics"), [m[key], count]);
  id("metrics").replaceChildren();
  for (const key of Object.keys(s.before)) putRow(id("metrics"), [m[key], s.before[key], s.after[key]]);
}

for (const [name, p] of Object.entries(policies)) {
  id("policy").add(new Option(p.kind + " · " + p.label, name));
}
if (policies.repair) id("policy").value = "repair";
if (id("policy").options.length === 1) {
  id("policy").disabled = true;
  id("source").textContent = "　/　"+m.single;
}
for (const c of cases) id("service").add(new Option(c.label, c.id));

function followLink() {
  const state = new URLSearchParams(location.hash.slice(1));
  for (const key of fields) {
    const value = state.get(key);
    if (Array.from(id(key).options).some(o => o.value === value)) id(key).value = value;
  }
  update();
}
for (const key of fields) {
  id(key).addEventListener("change", () => {
    update();
    const hash = "#" + new URLSearchParams(fields.map(k => [k, id(k).value]));
    try { history.replaceState(null, "", hash); }
    catch { location.hash = hash; }
  });
}
window.addEventListener("hashchange", followLink);
followLink();
id("report").hidden = false;
"""

if __name__ == "__main__":
    main()
