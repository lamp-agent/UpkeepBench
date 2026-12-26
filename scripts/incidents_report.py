"""Build a self-contained, English comparison of recorded upstream changes.

Run from the repository root with Python 3.10 or later.
    python scripts/incidents_report.py runs/incidents.html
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

from upkeepbench.incidents.catalog import ROOT, SIDES, suite, validate
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse


def _digest(text):
    return b64encode(sha256(text.encode("utf-8")).digest()).decode("ascii")


def _link(url, title):
    return (
        f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer" '
        f'referrerpolicy="no-referrer">{escape(title)} <span aria-hidden="true">↗</span></a>'
    )


def _value(label, field, record, differs):
    value = escape(json.dumps(record[field], ensure_ascii=False)) if field in record else "<em>Missing</em>"
    style = ' class="mismatch"' if differs else ""
    return f'<td{style}><span class="mobile" aria-hidden="true">{label}</span><code>{value}</code></td>'


def _field(key, before, after, expected):
    def mismatch(record):
        return key not in expected or key not in record or canonical(record[key]) != canonical(expected[key])

    return (
        f'<tr><th scope="row"><code>{escape(key)}</code></th>'
        + _value("Before", key, before, mismatch(before))
        + _value("After", key, after, mismatch(after))
        + _value("Expected", key, expected, False)
        + "</tr>"
    )


def _case(case, before, after):
    expected = case["expected"]
    labels = {"incident": "Fault input", "control": "Control"}
    statuses = []
    for label, observed in (("Before", before), ("After", after)):
        ok = canonical(observed) == canonical(expected)
        verdict = "matches" if ok else "differs"
        statuses.append(f'<span class="{verdict}">{label} {verdict}</span>')

    # Keep the expected field order. Also show extra keys from either revision.
    fields = dict.fromkeys([*expected, *before, *after])
    rows = "".join(_field(key, before, after, expected) for key in fields)
    plain = json.dumps(case["input"], indent=2, ensure_ascii=False)
    literal = json.dumps(case["input"], indent=2, ensure_ascii=True)
    unicode_view = ""
    if literal != plain:
        unicode_view = (
            f"<details><summary>Show Unicode escapes</summary><pre>{escape(literal)}</pre></details>"
        )
    kind = case["kind"]
    name = escape(case["id"])
    symptom = ""
    if kind == "incident":
        baseline = {**expected, **case["symptom"]}
        reproduced = canonical(before) == canonical(baseline)
        message = "Original fault reproduced" if reproduced else "Original fault did not reproduce"
        signature = escape(json.dumps(case["symptom"], indent=2, ensure_ascii=False))
        symptom = (
            f'<details class="signature"><summary>{message} · View the specified differences</summary>'
            f"<pre>{signature}</pre></details>"
        )
    return f"""
<section class="case" data-kind="{kind}">
  <div class="case-heading">
    <h3><span>{labels[kind]}</span><code>{name}</code></h3>
    <div class="status">{" ".join(statuses)}</div>
  </div>
  <table aria-label="Output fields for {name}">
    <thead><tr><th scope="col">Field</th><th scope="col">Before</th>
    <th scope="col">After</th><th scope="col">Expected</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  {symptom}
  <details class="input">
    <summary>Input shared by both revisions</summary>
    <pre>{escape(plain)}</pre>{unicode_view}
  </details>
</section>"""


def _later_case(name, case, actual, historical):
    """Keep equal outputs compact. Show the three recorded values for any changed field."""
    key = case["id"]
    before, after = (historical[name, key, side] for side in SIDES)
    fields = [field for field in after if canonical(after[field]) != canonical(actual[field])]
    label = f"<code>{escape(key)}</code>"
    if not fields:
        output = escape(json.dumps(actual, indent=2, ensure_ascii=False))
        return (
            f"<details><summary>{label} · Same output as after the fix</summary><pre>{output}</pre></details>"
        )
    message = "Output changed since the fix"
    if case["kind"] == "incident" and canonical(actual) == canonical(before):
        message = "Same output as before the fix"
    rows = "".join(
        f'<tr><th scope="row"><code>{escape(field)}</code></th>'
        + _value("Before", field, before, False)
        + _value("After", field, after, False)
        + _value("Later", field, actual, False)
        + "</tr>"
        for field in fields
    )
    return (
        f'<div class="delta">{label} · {message}</div>'
        f'<table aria-label="Changed fields for {escape(key)}"><thead><tr>'
        '<th scope="col">Changed field</th><th scope="col">Before fix</th>'
        '<th scope="col">After fix</th><th scope="col">Later revision</th>'
        f"</tr></thead><tbody>{rows}</tbody></table>"
    )


def _later(spec, historical, snapshot):
    plan, adapted, evidence = snapshot
    name, repo = spec["id"], spec["repo"]
    sha = plan["targets"][repo]
    base = "https://github.com/" + repo
    target = _link(f"{base}/commit/{sha}", f"{repo} · {sha[:9]}")
    if name in plan["unported"]:
        method = "Not covered"
        text = escape(plan["unported"][name]) + " No comparable output was recorded."
        rows = ""
    else:
        if name in adapted:
            method = "Ran with updated dependencies"
            text = escape(adapted[name].spec["scope"])
            mode = "adapted"
        else:
            method = "Ran directly"
            text = "The original check ran without dependency changes."
            mode = "direct"
        if name in evidence["summary"][mode]["unchanged"]:
            text += " The files used here are identical to those at the original fix."
        conditions = evidence[mode][name]["conditions"]
        rows = "".join(
            _later_case(name, case, conditions[case["id"]]["observed"], historical) for case in spec["cases"]
        )
    if name == "mem0-reset":
        blob = f"{base}/blob/{sha}"
        links = [
            _link(base + "/pull/5541", "Change #5541"),
            _link(blob + "/mem0/memory/main.py#L2155-L2157", "Memory client"),
            _link(blob + "/tests/memory/test_storage.py#L284-L301", "Storage test"),
        ]
        text += (
            "</p><p><b>The client changed how it handles resets.</b> The historical check writes "
            "through the same SQLiteManager after a reset. The later Memory client closes it and "
            "opens a new manager. The reopened control succeeds. The same-manager result alone "
            "does not establish a failure in the client.</p><p>" + " · ".join(links)
        )
    return (
        f'<details class="later"><summary>Later revision · {method}</summary>'
        f"<p>{target}</p><p>{text}</p>{rows}</details>"
    )


def _change(spec, records, snapshot):
    name = spec["id"]
    repo = spec["repo"]
    base = "https://github.com/" + repo
    links = [_link(spec["source"], "Upstream source")]
    for side in SIDES:
        revision = spec[side]
        links.append(_link(f"{base}/commit/{revision}", f"{side.title()} {revision[:9]}"))
    later = _later(spec, records, snapshot) if snapshot is not None else ""
    content = []
    for case in spec["cases"]:
        values = [records.pop((name, case["id"], side)) for side in SIDES]
        content.append(_case(case, *values))
    paths = "".join(f"<li><code>{escape(path)}</code></li>" for path in spec["files"])
    return f"""
<article id="change-{escape(name)}" data-change="{escape(name)}" data-repo="{escape(repo)}">
  <header>
    <div class="repo">{escape(repo)}</div>
    <h2>{escape(spec["title"])}</h2>
    <p class="fault">{escape(spec["fault"])}</p>
    <nav aria-label="Upstream links for {escape(name)}">{" ".join(links)}</nav>
  </header>
  <aside><strong>What this covers</strong> {escape(spec["scope"])}
    <details><summary>Upstream files ({len(spec["files"])})</summary><ul>{paths}</ul></details>
    {later}
  </aside>
  {"".join(content)}
</article>"""


def render(incidents, observations, totals=None, snapshot=None):
    """Format validated cases. Compute field differences in Python to preserve exact JSON types."""
    records = {}
    for row in observations:
        key = (row["incident"], row["condition"], row["side"])
        if key in records:
            raise ValueError("duplicate observation")
        records[key] = row["observed"]

    if not incidents:
        raise ValueError("no incidents")
    articles, repositories = [], set()
    counts = {"incident": 0, "control": 0}
    for name, incident in sorted(incidents.items()):
        spec = incident.spec
        validate(spec)
        if spec["id"] != name:
            raise ValueError("incident name mismatch")
        repositories.add(spec["repo"])
        for case in spec["cases"]:
            counts[case["kind"]] += 1
        try:
            articles.append(_change(spec, records, snapshot))
        except KeyError as exc:
            raise ValueError("missing observation") from exc
    if records:
        raise ValueError("unused observation")

    results = ""
    if totals is not None:
        results = (
            f'<p class="outcome">The fixes restored the expected output on {int(totals["corrected"])} of '
            f"{counts['incident']} fault inputs. Both revisions passed {int(totals['preserved'])} of "
            f"{counts['control']} controls.</p>"
        )
    followup = ""
    if snapshot is not None:
        plan, _, evidence = snapshot
        direct = len(evidence["summary"]["direct"]["completed"])
        adapted = len(evidence["summary"]["adapted"]["completed"])
        followup = (
            f"<p>On a later revision of each project, {direct}/{len(articles)} checks ran directly "
            f"and {adapted}/{len(articles)} ran after dependency updates. The remaining "
            f"{len(plan['unported'])} could not run. Open <b>Later revision</b> under each change "
            "to see the outputs or the reason for missing coverage.</p>"
        )
    return HTML.format(
        script=JS,
        script_hash=_digest(JS),
        styles=CSS,
        style_hash=_digest(CSS),
        changes=len(articles),
        repositories=len(repositories),
        faults=counts["incident"],
        controls=counts["control"],
        reports="".join(articles),
        results=results,
        followup=followup,
    )


def build(output):
    # Lazy import lets a source checkout show --help without opening any archive.
    from upkeepbench.incidents import snapshot
    from upkeepbench.incidents.study import check, verify_design

    summary = check()
    data = parse((ROOT / "ledger.json").read_bytes())
    if hash_value(data) != summary["ledger"]:
        raise ValueError("incident ledger changed after verification")
    items = suite()
    document = parse((ROOT / "design.json").read_bytes())
    if hash_value(document) != summary["design"]:
        raise ValueError("incident design changed after verification")
    verify_design(items, document)
    later = snapshot.check(items, document)
    page = render(items, data["observations"], summary["totals"], later)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(page)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("output", type=Path, metavar="OUTPUT.html")
    args = parser.parse_args()
    try:
        build(args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{style_hash}'; script-src 'sha256-{script_hash}'; base-uri 'none'; form-action 'none'">
<title>Historical fixes · UpkeepBench</title>
<style>{styles}</style>
</head>
<body>
<div class="wrap" id="top">
  <div class="brand"><b>UpkeepBench</b><span>Historical fixes</span></div>
  <div class="intro">
    <div>
      <h1>What changed after the fix?</h1>
      <p>Compare two revisions on the same input. A fault input exposes the original problem.
      A control checks a behavior that should stay intact.</p>
    </div>
    <dl>
      <div><dt>Upstream changes</dt><dd>{changes}</dd></div>
      <div><dt>Repositories</dt><dd>{repositories}</dd></div>
      <div><dt>Fault inputs</dt><dd>{faults}</dd></div>
      <div><dt>Controls</dt><dd>{controls}</dd></div>
    </dl>
  </div>
  {results}
  <div id="tools" hidden>
    <div class="selectors">
      <label>Repository<select id="repo"><option value="">All repositories</option></select></label>
      <label>Change<select id="change"></select></label>
      <div class="nav">
        <button type="button" id="prev" aria-label="Previous change">←</button>
        <span id="position"></span>
        <button type="button" id="next" aria-label="Next change">→</button>
      </div>
    </div>
    <fieldset id="kind"><legend class="sr">Inputs to show</legend>
      <label><input type="radio" name="kind" value="all" checked>All inputs</label>
      <label><input type="radio" name="kind" value="incident">Fault inputs</label>
      <label><input type="radio" name="kind" value="control">Controls</label>
    </fieldset>
    <span class="sr" id="selection" role="status"></span>
  </div>
  <details class="guide">
    <summary>How to read the comparisons</summary>
    <p>Each row compares a recorded field with its expected value. Shaded cells differ from the
    expectation. Types and list order matter. A missing field differs from an empty list.</p>
    <p>For a fault to reproduce, the earlier revision must show exactly the specified differences
    and match every other expected field. The revision immediately after the fix must match all fields.</p>
    {followup}
    <p>These results cover the behavior described for each change. They measure software behavior
    on selected inputs. They do not score an assistant's ability to find or repair the fault.
    The totals count the whole collection, including filtered entries.</p>
    <p>The report uses archived results and works offline. Source and revision links open GitHub
    in a new tab.</p>
    <code>python scripts/incidents_report.py runs/incidents.html</code>
  </details>
  <main>{reports}</main>
  <footer><a href="#top">Back to top ↑</a> <span>UpkeepBench · Recorded behavior on selected inputs</span></footer>
</div>
<script>{script}</script>
</body>
</html>
"""

CSS = """
:root{color-scheme:light;--ink:#142c39;--teal:#006558;--muted:#49616b;--line:#cedcd9;--paper:#f6f8f5}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
.wrap{width:min(1120px,92%);margin:auto}
a,summary{color:var(--teal);font-weight:600;cursor:pointer;text-underline-offset:3px}
a:hover,summary:hover{text-decoration:underline}
:focus-visible{outline:3px solid #1754c0;outline-offset:3px}
.sr{position:absolute;width:1px;height:1px;padding:0;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
h1,h2,h3,p,dl,dd,fieldset{margin:0}
h1,h2{font:normal clamp(34px,4.1vw,56px)/1.04 Georgia,serif;letter-spacing:-.04em;text-wrap:balance}
h2{font-size:clamp(28px,3.2vw,40px);max-width:43ch;margin-top:7px;line-height:1.12}
.brand,footer{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:18px 0;border-bottom:1px solid var(--line);color:var(--muted);font-size:14px}
.brand b{font-size:21px;color:var(--ink);letter-spacing:-.6px}
.brand b::before{content:"";display:inline-block;width:12px;height:12px;margin-right:9px;background:var(--teal);border-radius:50%}
.intro{display:grid;grid-template-columns:1.8fr 1fr;gap:32px;align-items:center;margin:34px 0}
.intro p,.fault{color:var(--muted);max-width:75ch;margin-top:12px}
.outcome{font-weight:600;color:var(--teal);margin:-8px 0 18px}
dl{display:grid;grid-template-columns:1fr 1fr;gap:12px;font-size:13px;color:var(--muted)}
dl div{border-left:2px solid #9db8ae;padding-left:14px;display:flex;flex-direction:column-reverse}
dd{color:var(--teal);font-size:28px;line-height:1.15;font-weight:650;font-variant-numeric:tabular-nums}
#tools{padding:18px 20px;background:#153748;color:white;border-radius:13px}
.selectors{display:grid;grid-template-columns:minmax(180px,1fr) minmax(0,2fr) auto;gap:14px;align-items:end}
label{font-size:14px;font-weight:550;min-width:0}
select,button{font:inherit;border:1px solid transparent;background:white;color:var(--ink);height:42px;border-radius:6px;cursor:pointer}
select{display:block;margin-top:6px;width:100%;padding:0 9px;text-overflow:ellipsis}
#tools :focus-visible{outline-color:#ffd898}
.nav{display:flex;align-items:center;justify-content:center;gap:10px;font-size:14px;font-variant-numeric:tabular-nums}
button{width:42px;font-size:20px;color:white;background:#2b5266;border-color:#7293a4}
button:hover:enabled{background:#436e81}
button:disabled{opacity:.55;cursor:default}
fieldset{border:0;display:flex;flex-wrap:wrap;gap:6px 22px;min-width:0;padding:14px 0 0}
fieldset label{display:flex;align-items:center;gap:7px;cursor:pointer;min-height:28px}
input{height:16px;width:16px;margin:0;accent-color:#72e6cb}
.guide{padding:13px 0 17px;color:var(--muted);font-size:14px}
.guide p{margin:9px 0;max-width:84ch}
article{margin-bottom:36px}
header{padding-top:14px}
.repo{font:600 14px/1.5 ui-monospace,Consolas,monospace;color:var(--teal)}
nav{display:flex;flex-wrap:wrap;gap:8px 20px;margin:15px 0;font-size:14px}
aside{background:#e7efeb;border-left:3px solid var(--teal);padding:12px 17px;color:#34505a;font-size:14px}
aside strong{display:block;color:var(--ink)}
aside details,.input details{margin-top:8px}
.later p,.delta{margin-top:9px}
.later table{margin-top:8px;background:white}
.delta{font-weight:600}
ul{padding-left:20px;margin:6px 0}
.case{background:white;border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:18px 0}
.case-heading,h3,.status{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px}
.case-heading{justify-content:space-between;padding:16px 18px}
h3{font-size:16px}
h3 code{color:var(--muted);font-size:14px;font-weight:450}
.status{gap:6px}
.status span{font-size:13px;font-weight:650;border-radius:5px;padding:4px 9px}
.differs{color:#853713;background:#ffebdb}
.matches{color:#025f4c;background:#e2f3ec}
code,pre{font:14px/1.5 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
table{width:100%;table-layout:fixed;border-collapse:collapse;text-align:left;font-size:14px}
th,td{border-top:1px solid var(--line);padding:10px 18px;vertical-align:top}
th{background:#f4f7f7}
tbody th{background:transparent;color:#34505a}
.mismatch{background:#fff1e5;color:#802f0d;box-shadow:inset 3px 0 #be5c20}
.mismatch code{font-weight:650}
.mobile{display:none}
.input,.signature{border-top:1px solid var(--line);padding:12px 18px;font-size:14px}
pre{padding:14px;background:#f4f7f7;border-radius:6px;color:var(--ink);margin:12px 0 4px}
footer{border-bottom:0;border-top:1px solid var(--line)}
@media(max-width:820px){
 .intro{grid-template-columns:1fr;gap:18px;margin:24px 0}
 dl{grid-template-columns:repeat(4,1fr)}
 .selectors{grid-template-columns:minmax(0,1fr) auto}
 .selectors label:nth-child(2){grid-column:1/-1;grid-row:2}
 th,td{padding:10px}
}
@media(max-width:640px){
 .wrap{width:92%}
 .brand{padding:12px 0}
 .brand b{font-size:18px}
 dl{grid-template-columns:1fr 1fr}
 dl div{padding-left:10px}
 dd{font-size:23px}
 #tools{padding:14px}
 .selectors{grid-template-columns:minmax(0,1fr);gap:10px}
 .nav{justify-content:space-between}
 fieldset{gap:5px 12px;padding-top:10px}
 fieldset label{font-size:13px}
 .case-heading,.input,.signature{padding:12px}
 table,tbody,tr,th,td{display:block}
 thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
 th{background:#f4f7f7!important}
 td{border:0;display:grid;grid-template-columns:74px minmax(0,1fr);gap:6px;padding:7px 10px}
 .mobile{display:block;color:var(--muted);font-size:13px;font-weight:550}
}
"""

JS = """
"use strict";
const byId = id => document.getElementById(id);
const repo = byId("repo"), change = byId("change"), kind = byId("kind");
const panels = Array.from(document.querySelectorAll("article[data-repo]"));
const repos = [...new Set(panels.map(p => p.dataset.repo))].sort();
for (const name of repos) repo.add(new Option(name, name));

function refresh(selected, writeLink) {
  change.replaceChildren();
  for (const p of panels) {
    if (!repo.value || p.dataset.repo === repo.value) {
      change.add(new Option(p.querySelector("h2").textContent, p.dataset.change));
    }
  }
  if (Array.from(change.options).some(option => option.value === selected)) change.value = selected;
  show(writeLink);
}
function show(writeLink) {
  const filter = kind.querySelector(":checked").value;
  const current = byId("change-" + change.value);
  for (const p of panels) p.hidden = p !== current;
  let total = 0;
  for (const item of current.querySelectorAll("[data-kind]")) {
    item.hidden = filter !== "all" && item.dataset.kind !== filter;
    if (!item.hidden) total++;
  }
  const n = change.options.length;
  byId("position").textContent = (change.selectedIndex + 1) + " of " + n;
  byId("prev").disabled = byId("next").disabled = n === 1;
  byId("selection").textContent = current.querySelector("h2").textContent +
    ". Showing " + total + (total === 1 ? " input." : " inputs.");
  if (writeLink && location.hash !== "#" + change.value) {
    try { history.replaceState(null, "", "#" + change.value); }
    catch { location.hash = change.value; }
  }
}
function move(step) {
  const n = change.options.length;
  change.selectedIndex = (change.selectedIndex + step + n) % n;
  show(true);
}
function followLink() {
  const id = location.hash.slice(1);
  const linked = panels.find(p => p.dataset.change === id);
  if (linked && repo.value && repo.value !== linked.dataset.repo) repo.value = "";
  refresh(linked ? id : change.value, false);
}
repo.addEventListener("change", () => refresh(change.value, true));
change.addEventListener("change", () => show(true));
kind.addEventListener("change", () => show(false));
byId("prev").addEventListener("click", () => move(-1));
byId("next").addEventListener("click", () => move(1));
window.addEventListener("hashchange", followLink);
followLink();
byId("tools").hidden = false;
"""

if __name__ == "__main__":
    main()
