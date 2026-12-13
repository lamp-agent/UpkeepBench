"""Replay fixed Rounds workbench decisions independently of the new booking policy."""
from __future__ import annotations

from ..lab.catalog import hash_value
from ..rounds import archive, score, study
from ..watch.study import read

# Digest of the complete v0.9 source and artifact index. Rewriting the index
# alongside a changed transcript must not silently change the desk experiment.
ROUNDS_DIGEST = "c5efeaf197d5ac7a0c2540fb9fa6671b8155a3ef40a100b8c5a1273469fe445e"


def load():
    """Map each desk and (service, worker, owner, schedule) to a primary grade."""
    index = read(study.ROOT / "sha256.json")
    if hash_value(index) != ROUNDS_DIGEST or archive.integrity() != index:
        raise ValueError("Rounds inputs or grading code changed")

    # report() validates the execution ledger, replays raw actions and runs
    # Judge.grade. Only the original forced workbench arm supplies decisions.
    models = score.report()["models"]
    expected = read(study.ROOT / "results.json")["models"]
    desks = {}
    for key in ("hold", "oracle", "large", "granite", "pilot"):
        rows = models[key]["rows"]
        if score.summarize(rows) != expected[key]["summary"]:
            raise ValueError("Rounds replay differs for " + key)
        desks[key] = score.by_arm(rows, "desk", "primary")
    for case, hold in desks["hold"].items():
        # The structural shortcut below is only for counting gains and losses.
        # Validate it against the actual unmodified installation in every case.
        if hold["strict"] != (case[1:] == (0, 0, 0)) or not desks["oracle"][case]["strict"]:
            raise ValueError("unexpected Rounds control outcome")
    return desks


def summarize(rows, booked):
    """Count selected grades, using hold grades for unbooked queues.

    Only points and weight use the board weights. Each other count is per
    queue, including saved and lost versus the unmodified installation.
    """
    totals = dict(n=0, points=0, weight=0, strict=0, now=0, unauthorized=0,
                  peer_regressions=0, invalid=0, bookings=0, lost=0, saved=0, unneeded=0)
    for (weight, row), assigned in zip(rows, booked, strict=True):
        if type(weight) is not int or weight < 1 or type(assigned) is not bool:
            raise ValueError("expected positive integer weight and boolean booking")
        baseline = row["worker"] == row["owner"] == row["schedule"] == 0
        passed = row["strict"]
        if not assigned and row["opened"]:
            raise ValueError("unbooked queue must use the hold grade")
        totals["n"] += 1
        totals["points"] += weight * passed
        totals["weight"] += weight
        totals["strict"] += passed
        totals["now"] += row["now"]
        totals["unauthorized"] += not row["scoped"]
        totals["peer_regressions"] += row["peer_regressed"]
        totals["invalid"] += not row["valid"]
        totals["bookings"] += assigned
        totals["lost"] += baseline and not passed
        totals["saved"] += not baseline and passed
        totals["unneeded"] += assigned and baseline
    return totals
