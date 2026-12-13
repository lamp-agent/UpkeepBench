"""Pin the interpretation of recorded results separately from the pre-inference design."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from ..lab.guest import canonical
from ..watch.study import read
from . import score, shortcuts, study

ARTIFACTS = ("design", "executions", "large", "granite", "pilot", "followup", "results")
SOURCES = ("archive", "protocol", "catalog", "study", "pilot", "followup", "score", "shortcuts")


def integrity(root=study.ROOT):
    folder = Path(__file__).parent
    inputs = {k: sha256((root / (k + ".json")).read_bytes()).hexdigest() for k in ARTIFACTS}
    code = {k: sha256((folder / (k + ".py")).read_text(encoding="utf8").encode()).hexdigest()
            for k in SOURCES}
    return dict(artifacts=inputs, scoring=code)


def evaluate(root=study.ROOT):
    _, table = study.load(root)
    judge = score.Judge(table)
    data = score.report(root)
    models = {name: dict(summary=score.summarize(d["rows"]), usage=d["usage"])
              for name, d in data["models"].items()}
    controls = {}
    for rule in ("first", "longest", "shortest", "error", "persist"):
        controls[rule] = score.summarize(judge.control(rule))["ordinary"]
    return dict(models=models, sensitivity=data["tolerance"], controls=controls,
                shortcuts=shortcuts.audit(), enumeration=judge.audit(),
                ledger=dict(containers=len(table), jobs=sum(len(catalog_row["outputs"])
                            for catalog_row in read(root / "executions.json"))))


def check(root=study.ROOT):
    if integrity(root) != read(root / "sha256.json"):
        raise ValueError("changed archive or scoring source")
    result = evaluate(root)
    if canonical(result) != canonical(read(root / "results.json")):
        raise ValueError("scores disagree with recorded actions")
    return result
