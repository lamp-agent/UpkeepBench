"""Separate standards-derived fixtures from version-pinned software observations."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from ..field import panel
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..relay import catalog as relay
from ..watch import catalog as watch
from .events import require

FORMATS = {
    "bikes": ["GBFS 2.3", "GBFS 3.0"],
    "books": ["EPUB 2 NCX", "EPUB 3 navigation"],
    "notebooks": ["Jupyter notebook 3.0", "Jupyter notebook 4.0"],
    "reading": ["JSON Feed 1", "JSON Feed 1.1"],
}


def archive(path):
    return parse(Path("studies", path + ".json").read_bytes())


def _note(name):
    path = Path("docs/sources", name + ".md")
    text = path.read_text(encoding="utf8")
    links = re.findall(r"\]\((https?://[^\s)]+)\)", text)
    require(links, f"{name}: missing source links")
    return {"notes": path.as_posix(), "urls": list(dict.fromkeys(links)), "upstream_commit": None}


def formats():
    fixtures = panel.load(42)
    manifest = archive("field-v0.3/actions")["manifest"]
    require(panel.manifest(fixtures) == manifest, "field fixtures differ from the public pilot")
    require({s.name for s in fixtures} == set(FORMATS), "unregistered development generator")
    records = {}
    for i, fixture in enumerate(fixtures):
        name = fixture.name
        path = Path(f"upkeepbench/field/{name}.py")
        require(path.is_file(), f"{name}: missing authored fixture")
        records[name] = {
            **_note(name),
            "formats": FORMATS[name],
            "fixture": path.as_posix(),
            "fixture_digest": manifest["cases"][i],
            "source": f"studies/field-v0.3/actions.json#/manifest/cases/{i}",
        }
    return records


def _versions(lock, pair):
    return [{"release": wheel, "url": lock[wheel][1], "sha256": lock[wheel][2]} for wheel in pair]


def _controlled(study, families):
    rows = archive(study + "/audit")
    coverage = Counter((r["family"], r["upgrade"]) for r in rows if r["valid"] is True)
    require(sum(coverage.values()) == len(rows), "partial historical software check")
    require(set(coverage) == {(n, b) for n in families for b in (True, False)}, "unpaired versions")
    return {name: [coverage[name, b] for b in (False, True)] for name in families}


def _rounds():
    rows = archive("rounds-v0.9/executions")
    require(hash_value(rows) == archive("rounds-v0.9/design")["ledger"], "rounds ledger changed")
    index = hash_value(archive("rounds-v0.9/sha256"))
    require(index == archive("attention-v0.10/design")["desk_index"], "attention index mismatch")
    counts = Counter()
    for row in rows:
        src = row["source"]
        name, version, *_ = src["key"]
        wheels = watch.packages(name, version)
        require(wheels == src["wheels"], f"{name}: rounds release mismatch")
        checksums = [watch.LOCK[w][2] for w in wheels]
        require(src["wheel_checksums"] == checksums, f"{name}: wheel digest mismatch")
        require(src["count"] == len(row["outputs"]), "rounds request count mismatch")
        counts[name, version] += src["count"]
    return counts


def _relay():
    panel = archive("relay-v0.11/design")["panel"]
    require(canonical(panel) == canonical(relay.manifest()), "relay panel changed")
    doc = archive("relay-v0.11/ledger")
    require(hash_value(doc) == archive("relay-v0.11/index")["ledger"], "relay ledger changed")
    counts = Counter()
    for row in doc["entries"]:
        src = row["source"]
        name, version = src["name"], src["version"]
        app = relay.module(name)
        wheel = app.PAIR[version]
        require(src["wheel"] == wheel and src["sha256"] == app.LOCK[wheel][2], "relay release mismatch")
        require(src["count"] == len(row["outputs"]), "relay request count mismatch")
        counts[name, version] += src["count"]
    summary = archive("relay-v0.11/results")["unique"]
    require(
        summary == {"jobs": sum(counts.values()), "batches": len(doc["entries"])}, "relay totals changed"
    )
    return counts


def _reuse(design):
    panel = archive("methods-v0.6/format-design")["panel"]
    require(design["digest"] == panel, "methods panel changed")
    early = archive("watch-v0.5/evidence")
    later = archive("methods-v0.6/evidence")
    shared = early.keys() & later.keys()
    require(all(canonical(early[k]) == canonical(later[k]) for k in shared), "shared evidence differs")
    return {
        "watch_records": len(early),
        "methods_records": len(later),
        "identical_records": len(shared),
        "watch_digest": hash_value(early),
        "methods_digest": hash_value(later),
    }


def packages():
    design = archive("watch-v0.5/design")
    original = archive("upgrade-v0.4/design")
    require(hash_value(watch.WHEELS) == original["wheel_lock"], "upgrade lock mismatch")
    require(hash_value(watch.LOCK) == design["panel"]["lock"], "watch lock mismatch")
    require(canonical(watch.PAIRS) == canonical(design["panel"]["pairs"]), "watch releases changed")
    original_checks = _controlled("upgrade-v0.4", watch.PRIOR)
    watch_checks = _controlled("watch-v0.5", watch.PAIRS)
    counts = _rounds()
    records = {}
    for name, pair in watch.PAIRS.items():
        if name in watch.PRIOR:
            require(watch.PRIOR[name] == pair, "upgrade versions differ")
        records[name] = {
            **_note(name),
            "versions": _versions(watch.LOCK, pair),
            "upgrade_audit_rows": original_checks.get(name),
            "watch_audit_rows": watch_checks[name],
            "rounds_requests": [counts[name, v] for v in (0, 1)],
            "ledger": "studies/rounds-v0.9/executions.json",
        }
    counts = _relay()
    for name in relay.NAMES:
        app = relay.module(name)
        records[name] = {
            "urls": list(app.SOURCES),
            "upstream_commit": None,
            "versions": _versions(app.LOCK, app.PAIR),
            "relay_requests": [counts[name, v] for v in (0, 1)],
            "ledger": "studies/relay-v0.11/ledger.json",
        }
    for name, row in records.items():
        require(all(row.get("rounds_requests") or row["relay_requests"]), f"{name}: no paired evidence")
    return records, _reuse(design)
