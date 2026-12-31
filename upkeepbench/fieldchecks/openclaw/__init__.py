"""Two narrowly scoped OpenClaw interface checks against a later, pinned commit."""

from __future__ import annotations

from unicodedata import normalize

from ...incidents import snapshot, study
from ...lab.catalog import hash_value
from ...lab.guest import canonical, parse
from . import runner

KEYWORD = "claw-keyword-recall"
SESSIONS = "claw-session-sync"
RECEIPT = "a712907608b8608b9ac8527f7afd66296404345d3ddf0968d8d751b6c7d3ba78"


def cases():
    """Keep the failed historical entries intact and reuse their inputs, including controls."""
    spec = runner.manifest()
    items, document, _, _ = study.load()
    targets, _, past = snapshot.check(items, document)
    if spec["revision"] != targets["targets"][spec["repo"]] or spec["snapshot"] != snapshot.RECEIPT:
        raise ValueError("changed later revision or incident snapshot")
    rows = []
    for name in (KEYWORD, SESSIONS):
        historical = past["direct"][name]
        if name not in targets["unported"] or hash_value(items[name].cases) != spec["cases"][name]:
            raise ValueError("unexpected input set")
        for path, stamp in historical["files"].items():
            if path in spec["files"] and any(spec["files"][path][k] != v for k, v in stamp.items()):
                raise ValueError("shared upstream file changed")
        rows.extend((name, case) for case in items[name].cases)
    return rows


def _recall(inputs, observation, variants):
    # These two archived queries contain only space-separated words of length >= 3.
    # Independently check the recorded clauses, parameter and row IDs on those inputs.
    terms, literals, alternatives = [], [], []
    for word in inputs["query"].split():
        forms = (
            list(dict.fromkeys([word, normalize("NFC", word), normalize("NFD", word)]))
            if variants
            else [word]
        )
        pieces = [{"kind": "term", "text": text} for text in forms]
        quoted = " OR ".join(f'"{text}"' for text in forms)
        terms.append(pieces[0] if len(forms) == 1 else {"kind": "any", "clauses": pieces})
        literals.append(quoted if len(forms) == 1 else f"({quoted})")
        alternatives.append(forms)
    hits = [
        n
        for n, note in enumerate(inputs["notes"], 1)
        if all(any(form.casefold() in note.casefold() for form in options) for options in alternatives)
    ]
    expected = {
        "query": {"kind": "all", "clauses": terms},
        "match": " AND ".join(literals),
        "rows": hits,
        "intact": True,
    }
    if canonical(observation) != canonical(expected):
        raise ValueError("unexpected Unicode alternatives, MATCH parameter or note results")
    return {"matched_rows": observation["rows"], "notes_intact": observation["intact"]}


def _session(inputs, observation):
    scan, plan = observation["scan"], observation["plan"]
    paths = [f["path"] for f in inputs["live"]]
    stale = any(row["path"] not in paths for row in inputs["index"])
    if (
        set(observation) != {"scan", "plan", "dirty", "reconcile", "admitted"}
        or set(scan) != {"dirtyFiles", "hasStaleIndexedPaths"}
        or set(plan) != {"activePaths", "existingRows", "indexAll"}
        or type(observation["admitted"]) is not bool
        or plan["indexAll"] is not inputs["rebuild"]
        or plan["activePaths"] != paths
        or canonical(plan["existingRows"]) != canonical(inputs["index"])
        or scan["hasStaleIndexedPaths"] is not stale
        or observation["reconcile"] is not stale
        or observation["dirty"] is not (stale or bool(scan["dirtyFiles"]))
    ):
        raise ValueError("inconsistent session scan, index or plan")
    return {
        "sync_allowed": observation["admitted"],
        "reindex_all": observation["admitted"] and plan["indexAll"],
        "active_paths": plan["activePaths"],
        "changed_paths": scan["dirtyFiles"],
        "cached_hashes": [row["hash"] for row in plan["existingRows"]],
    }


def assess(record):
    """Translate only fields with a counterpart in the old contract."""
    tasks = cases()
    raw = record["observations"]
    if (
        set(record) != {"runtime", "observations"}
        or set(record["runtime"]) != {"node", "sqlite"}
        or not all(isinstance(v, str) and v for v in record["runtime"].values())
        or set(raw) != {KEYWORD, SESSIONS}
        or {(n, k) for n, v in raw.items() for k in v} != {(n, c["id"]) for n, c in tasks}
    ):
        raise ValueError("incomplete or extra observations")
    outcomes = {}
    for name, case in tasks:
        key = case["id"]
        row = raw[name][key]
        if name == KEYWORD:
            if set(row) != {"body", "without_variants"}:
                raise ValueError("both search conditions are required")
            projected = _recall(case["input"], row["body"], True)
            other = _recall(case["input"], row["without_variants"], False)
            if canonical(other) != canonical({**case["expected"], **case.get("symptom", {})}):
                raise ValueError("unexpected result with Unicode variants disabled")
        else:
            projected = _session(case["input"], row)
        if study.differences(case, projected):
            raise ValueError(f"changed projection for {name}/{key}")
        outcomes.setdefault(name, {})[key] = projected
    return {"design": runner.LOCK, "record": record, "projections": outcomes}


def check():
    archive = parse((runner.ARTIFACTS / "observations.json").read_bytes())
    result = assess(archive["record"])
    if canonical(result) != canonical(archive) or hash_value(result) != RECEIPT:
        raise ValueError("OpenClaw follow-up differs from the archive")
    return result


def rerun(*, cache=runner.DEFAULT_CACHE, checkout=None, reverse=False):
    """Compare raw output across runtime versions. Report the actual versions separately."""
    expected = check()
    actual = assess(runner.capture(cases(), cache=cache, checkout=checkout, reverse=reverse))
    if canonical(actual["record"]["observations"]) != canonical(expected["record"]["observations"]):
        raise ValueError("fresh OpenClaw observations differ")
    return actual
