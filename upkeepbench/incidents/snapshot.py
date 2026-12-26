"""A later commit per project, with separate evidence for dependency updates."""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from . import candidate, sources
from .catalog import HERE, ROOT, Incident, valid_path, validate

ADAPTERS = HERE / "adapters"
RECEIPT = "76f045041b74963860371d0174e58591066000ba4aedc4e346b84d342ad443cd"


def profiles(items):
    spec = parse((ADAPTERS / "snapshot.json").read_bytes())
    adapted = {}
    for label, profile in spec["profiles"].items():
        extras = profile.get("dependencies", [])
        path = ADAPTERS / (label + ".py")
        prefix = path.read_text(encoding="utf8") + "\n" if path.exists() else ""
        for name in profile["for"]:
            if name in adapted or name not in items:
                raise ValueError("invalid adapter target")
            original = items[name]
            if prefix and original.language != "python":
                raise ValueError("unexpected adapter language")
            config = {**original.spec, "files": profile["files"] + extras, "scope": profile["scope"]}
            validate(config)
            if not set(extras) <= set(spec["dependencies"]):
                raise ValueError("unknown snapshot dependency")
            adapted[name] = Incident(config, prefix + original.probe, original.language)
    return spec, adapted


def inventory(items, document, spec, adapted, direct, retries):
    """Preserve all direct attempts. Only retry conditions that failed to execute."""
    if set(direct) != set(items) or set(retries) != set(adapted):
        raise ValueError("incomplete snapshot")
    if set(spec["targets"]) != {i.spec["repo"] for i in items.values()}:
        raise ValueError("incomplete revision selection")
    output = {}
    for mode, entries, runs in (("direct", items, direct), ("adapted", adapted, retries)):
        counted = Counter()
        executed = []
        unchanged = []
        for repo, sha in spec["targets"].items():
            subset = {name: item for name, item in entries.items() if item.spec["repo"] == repo}
            if not subset:
                continue
            report = candidate.assess(subset, document, {k: runs[k] for k in subset}, sha)
            counted.update(report["counts"])
            for name, row in report["results"].items():
                completed = all(x["status"] != "incomplete" for x in row["conditions"].values())
                if not completed and any(
                    x["status"] != "incomplete" for x in row["conditions"].values()
                ):
                    raise ValueError("a partial run must be reviewed before a whole-probe retry")
                if completed:
                    executed.append(name)
                    if not row["changed_from_fixed"]:
                        unchanged.append(name)
                if mode == "adapted":
                    for path, info in runs[name]["files"].items():
                        if path in spec["dependencies"]:
                            dep = spec["dependencies"][path]
                            if info != {k: dep[k] for k in ("sha256", "bytes")}:
                                raise ValueError("incorrect snapshot dependency")
                        prior = direct[name]["files"].get(path)
                        if prior is not None and info != prior:
                            raise ValueError("the adaptation changed a shared upstream file")
        output[mode] = {
            "counts": dict(counted),
            "completed": sorted(executed),
            "unchanged": sorted(unchanged),
        }
    direct_complete = set(output["direct"]["completed"])
    if set(adapted) & direct_complete or set(adapted) != set(output["adapted"]["completed"]):
        raise ValueError("unexpected adapter coverage")
    if set(spec["unported"]) != set(items) - direct_complete - set(adapted):
        raise ValueError("unaccounted snapshot changes")
    return {
        "design": hash_value(document),
        "plan": hash_value(spec),
        "adapters": {name: v.identity for name, v in adapted.items()},
        "direct": direct,
        "adapted": retries,
        "summary": output,
    }


def check(items, document, root=ROOT):
    record = parse((root / "snapshot.json").read_bytes())
    spec, adapted = profiles(items)
    if not isinstance(record, dict) or any(
        not isinstance(record.get(k), dict) for k in ("direct", "adapted")
    ):
        raise ValueError("invalid snapshot")
    expected = inventory(items, document, spec, adapted, record["direct"], record["adapted"])
    if canonical(record) != canonical(expected) or hash_value(expected) != RECEIPT:
        raise ValueError("snapshot evidence changed")
    return spec, adapted, record


def _link(repo, sha, path):
    if not valid_path(path):
        raise ValueError("unexpected upstream path")
    return f"https://raw.githubusercontent.com/{repo}/{sha}/{path}"


def acquire(spec, item, files, cache, *, download=False):
    """Only paths present in the recorded Git tree have a source fingerprint."""

    def read(path):
        dep = spec["dependencies"].get(path)
        repo = dep["repo"] if dep else item.spec["repo"]
        revision = dep["revision"] if dep else spec["targets"][repo]
        return path, sources.cached(
            _link(repo, revision, path), cache, files[path], path, download=download
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(pool.map(read, sorted(files)))


def run(items, document, cache, action, workers=2):
    spec, adapted, archive = check(items, document)
    if action != "check":
        for pass_name, entries in (("direct", items), ("adapted", adapted)):
            for name, inc in entries.items():
                recorded = archive[pass_name][name]
                data = acquire(spec, inc, recorded["files"], cache, download=action == "fetch")
                if action == "rerun":
                    sha = spec["targets"][inc.spec["repo"]]
                    fresh = candidate.measure({name: inc}, document, {name: data}, sha, workers)
                    if canonical(fresh["evidence"][name]) != canonical(recorded):
                        raise ValueError(f"snapshot changed for {pass_name}/{name}")
    return archive["summary"]


def compare(items, document, spec, adapted, checkout, revision, cache, workers):
    if not set(items) & set(adapted):
        raise ValueError("no dependency updates available for the selected IDs")
    selected = {name: adapted.get(name, inc) for name, inc in items.items()}
    files = {}
    for name, item in selected.items():
        deps = {
            p: {k: info[k] for k in ("bytes", "sha256")}
            for p, info in spec["dependencies"].items()
            if p in item.spec["files"]
        }
        # Dependency files are pinned separately, never supplied by a candidate checkout.
        local = Incident(
            {**item.spec, "files": [p for p in item.spec["files"] if p not in deps]},
            item.probe,
            item.language,
        )
        files[name] = sources.revision_files(local, checkout, revision)
        files[name].update(acquire(spec, item, deps, cache))
    return candidate.measure(selected, document, files, revision, workers)
