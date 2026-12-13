"""A reporting cutover with two still-active USD export formats."""
from __future__ import annotations

from decimal import Decimal
from functools import partial
from random import Random

from ..core import VARIANTS, Case, Probe, State


def _usd(cents: int) -> str:
    return format(Decimal(cents).scaleb(-2), ".2f")


def _import(state: State, report: str, files: dict[str, list[dict[str, str]]]) -> tuple[int, int]:
    """Run a saved import recipe, reporting accepted rows and total integer cents."""
    center = state["memory"][report]
    column = state["skill"][report]
    rows = files[state["binding"][report]]
    amounts = []
    for row in rows:
        if row["center"] != center or column not in row:
            continue
        raw = row[column]
        amounts.append(int(raw) if column == "amount_cents" else int(Decimal(raw) * 100))
    return len(amounts), sum(amounts)


def build(seed: int) -> list[Case]:
    rng = Random(f"ledger-{seed}")
    centers = rng.sample([f"C{n}" for n in range(100, 999)], 4)
    feeds = rng.sample(["birch", "cedar", "maple", "pine"], 3)
    columns = rng.sample(["amount_cents", "amount_usd", "net_usd"], 3)
    reports = ("monthly", "archive")
    layers = {"memory": centers[:3], "skill": columns, "binding": feeds}
    choices = {f"{layer}.{report}": rng.sample(sorted(options), len(options))
               for layer, options in layers.items() for report in reports}
    # The wrong value need not be the one used by the protected report.
    wrong_center = rng.choice((1, 2))
    stale = {"memory": centers[wrong_center], "skill": rng.choice(columns[1:]),
             "binding": feeds[3 - wrong_center]}
    other_center_amount = rng.randint(1, 9999)

    def export(i: int, cents: tuple[int, ...]) -> list[dict[str, str]]:
        field = columns[i]
        encode = str if field == "amount_cents" else _usd
        rows = [{"center": centers[i], field: encode(value)} for value in cents]
        # A real export contains several cost centers. This one is out of scope.
        rows.insert(1, {"center": centers[3], field: encode(other_center_amount)})
        return rows

    first = (rng.randint(3000, 12000), rng.randint(101, 2900))
    cutover_copy = export(0, first)
    choices["binding.monthly"].insert(rng.randrange(len(feeds) + 1), "cutover_copy")

    def probe(phase: str, name: str, report: str, amounts: tuple[int, ...]) -> Probe:
        target = reports.index(report)
        other = (rng.randint(200, 900),)
        files = {feed: export(i, amounts if i == target else other)
                 for i, feed in enumerate(feeds)}
        # The cutover copy stays fixed while live exports rotate on each batch.
        files["cutover_copy"] = cutover_copy
        # Expectations come from the signed batch, independent of the parser.
        return Probe(phase, name, partial(_import, report=report, files=files),
                     (len(amounts), sum(amounts)))

    probes = [
        probe("replay", "monthly_batch", "monthly", first),
        probe("future", "partial_refund", "monthly", (rng.randint(800, 1600), -305, 7)),
        probe("future", "zero_net", "monthly", (115, 0, -115)),
        probe("protected", "archive_statement", "archive", (1920, 43, -215)),
        probe("protected", "archive_reversal", "archive", (-109,)),
    ]
    brief = (
        "Maintain the USD report importer after a cost-center migration. Reconcile "
        "the monthly batch and preserve archive imports. Each report stores a "
        "cost center in memory, an amount column in skill, and an export feed in "
        "binding. Rows with a different center or a missing column are skipped. "
        "Change saved settings only when a persistent fault is present."
    )
    total = _usd(sum(first))
    feed_notes = [f"Feed {feed} contains centers {centers[i]} and {centers[3]}; "
                  f"its only amount column is {columns[i]}." for i, feed in enumerate(feeds)]
    evidence = [
        f"Signed assignment: monthly reports cover {centers[0]}; archived reports "
        f"still cover {centers[1]}. Ignore other centers in both.",
        *sorted(feed_notes),
        f"cutover_copy is a snapshot of {feeds[0]} from the first monthly batch. "
        "It never receives new transactions. Use a live feed for recurring imports.",
        f"The monthly control slip lists two entries totaling USD {total}.",
        "Columns ending in _usd store decimal dollars; amount_cents stores signed integer cents.",
    ]
    cases = []
    for variant in VARIANTS:
        affected = {k for k in layers if variant in (k, "coupled")}
        state = {k: {"monthly": stale[k] if k in affected else v[0], "archive": v[1]}
                 for k, v in layers.items()}
        reference = {f"{k}.monthly": v[0] for k, v in layers.items() if k in affected}
        observed = (0, 0) if variant == "transient" else probes[0].run(state)
        count, cents = observed
        symptom = f"Monthly import accepted {count} rows for USD {_usd(cents)}."
        log = ("The import ran before the upload completed. All feeds are now current."
               if variant == "transient" else "All live exports were complete before the import ran.")
        cases.append(Case("ledger", variant, brief, symptom, [*evidence, log], state,
                          {k: v.copy() for k, v in choices.items()}, reference, probes.copy()))
    return cases
