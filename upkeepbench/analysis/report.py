"""Compact Markdown for the two fixed public panels."""

from __future__ import annotations


def _delta(value):
    return f"{100 * value:+.2f}" if value else "0.00"


def _deltas(row):
    estimate = row["estimate"]
    roots = estimate["root_deltas"]
    return " | ".join(_delta(x) for x in (estimate["delta"], roots["invoices"], roots["reminders"]))


def _table(headers, rows):
    yield "| " + " | ".join(headers) + " |"
    yield "| " + " | ".join("---" for _ in headers) + " |"
    yield from rows
    yield ""


def _variation_rows(doc):
    for row in doc["contrasts"]:
        counts = row["estimate"]["observed"]
        repeat = row["original_repeat"]
        check = f"{repeat['path_changed']}/{repeat['batches']}" if repeat else "n/a"
        yield (
            f"| {row['controller']} | {row['revision']} | {counts['both']} | {counts['left_only']} "
            f"| {counts['right_only']} | {counts['neither']} | {row['first_changed']} | {check} "
            f"| {_deltas(row)} |"
        )


def _cross_rows(doc):
    for row in doc["contrasts"]:
        c = row["passes"]["first"]
        yield (
            f"| {row['controller']} | {row['changed_role']} | {row['measured_wording']} "
            f"| {c['changed']} | {c['new_damage']} | {c['avoided_damage']} | {c['both_immediate']} "
            f"| {_deltas(row)} |"
        )


def _cell_rows(doc):
    for name, row in doc["same_input"].items():
        cells = row["correct_releases_first"]
        yield (
            f"| {name} | {row['settings_changed']} | {row['actions_changed']} | {cells['00']} "
            f"| {cells['01']} | {cells['10']} | {cells['11']} |"
        )


def markdown(doc):
    single = doc["study"] == "cross"
    title = "One speaker changes wording" if single else "Both speakers change wording"
    lines = [
        f"# {title}",
        "",
        f"Descriptive results from {doc['pairs_in_export']:,} paired rows. "
        "The same 72 starting cases recur across conditions and controllers.",
        "",
        "Differences are rewritten minus original, in percentage points. "
        "Invoices and reminders have equal weight. Each service column shows what remains "
        "when the other service is omitted. The two services share a design, so no interval is reported.",
        "",
    ]
    deltas = ["Difference", "Invoices", "Reminders"]
    if single:
        lines += [
            "Differences measure the correctness of the other person's saved value on the first pass. "
            "A change can correct a mistake or replace one wrong value with another. "
            "The damage columns cover only the 24 settings that started correct.",
            "",
        ]
        lines.extend(
            _table(
                [
                    "Controller",
                    "Reworded",
                    "Other wording",
                    "Changed / 72",
                    "New damage / 24",
                    "Avoided damage / 24",
                    "Both immediate / 72",
                    *deltas,
                ],
                _cross_rows(doc),
            )
        )
        lines += [
            "## Identical inputs and correct releases",
            "",
            "Compare 288 identical inputs across two passes. The last four columns count correct "
            "releases out of 72 first-pass batches. The digits denote the requester and colleague "
            "respectively. 0 means original, 1 means rewritten.",
            "",
        ]
        lines.extend(
            _table(
                ["Controller", "Setting changes", "Action changes", "00", "01", "10", "11"],
                _cell_rows(doc),
            )
        )
        sample = doc["example"]
        lines += [
            f"On {sample['occurrence']} with {sample['controller']}, the saved pair changed from "
            f"({', '.join(sample['10']['installed'])}) to ({', '.join(sample['11']['installed'])}).",
            "",
        ]
    else:
        lines += [
            "Differences measure minimum-cost success. Each row covers 72 starts with three "
            "redelivery schedules each. The first four outcomes sum to 216. The repeat column "
            "counts changed paths on the original wording compared with the earlier collection.",
            "",
        ]
        lines.extend(
            _table(
                [
                    "Controller",
                    "Store",
                    "Both",
                    "Original only",
                    "Rewrite only",
                    "Neither",
                    "First action changed",
                    "Repeat changes",
                    *deltas,
                ],
                _variation_rows(doc),
            )
        )
    lines.append("Archive receipt `" + doc["receipt"] + "`")
    return "\n".join(lines) + "\n"
