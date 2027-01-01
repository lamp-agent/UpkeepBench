"""Rebuild the local model tables from verified pilot archives without model inference."""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import pilot_inventory as inventory
from scripts.audit_orders import check_panel
from scripts.audit_weekly import crosscheck
from upkeepbench.autonomy.worlds import CUES
from upkeepbench.joint import pilot as joint
from upkeepbench.joint.worlds import CASES
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse

TARGET = inventory.STUDIES.parent / "docs" / "paper" / "local-models.md"
LABELS = {"qwen": "Qwen", "granite": "Granite", "large": "Local 27B"}


def load_panel(root, model, study, expected):
    folder = root / inventory.DESIGNS[study][0]
    if study == "joint":
        # Keep the reconstructed per-day evidence from the same single offline replay.
        path = folder / f"{model}.json"
        if not path.is_file():
            raise inventory.Missing()
        doc = parse(path.read_bytes())
        inventory._check_weights(doc["identity"], expected)
        report = joint.inspect(doc)
        plan = joint.plan()
        if (
            canonical(doc["design"]) != canonical(plan)
            or len(report["episodes"]) != plan["episodes"]
        ):
            raise inventory.Missing()
        crosscheck(report)
        return doc["identity"], doc["usage"], report

    path = folder / model / ("match.json" if study == "native" else "summary.json")
    saved = path.read_bytes() if path.is_file() else None
    inventory.verify_panel(root, model, study, expected)
    if path.read_bytes() != saved:
        raise ValueError("summary changed during replay")
    result = parse(saved)
    if study == "autonomy":
        episodes = check_panel(path.parent, result)
        return {
            **result,
            "diagnostics": order_diagnostics(episodes),
            "settings": order_settings(episodes["all"]),
        }
    trace = parse(path.with_name("nanobot.json").read_bytes())
    if hash_value(trace) != result["local"]["source_digest"]:
        raise ValueError("invoice decisions changed during replay")
    # The original invoice format predates the device field. Keep the
    # operator's declaration separate from the four execution receipts.
    declaration = path.with_name("device.json")
    if declaration.is_file():
        device = parse(declaration.read_bytes())
        if (
            not isinstance(device, dict)
            or set(device) != {"device", "source_digest"}
            or device["source_digest"] != result["local"]["source_digest"]
            or device["device"] not in ("cpu", "cuda", "metal", "other")
        ):
            raise ValueError("invalid or mismatched invoice device declaration")
        result["local"]["provider"]["device"] = device["device"]
    return result["local"], trace


def ratio(value, total):
    return f"{value}/{total}" if total else "n/a"


def table(header, rows):
    def line(cells):
        return "| " + " | ".join(map(str, cells)) + " |"

    columns = header.split("|")
    return "\n".join(
        [line(columns), line(["---"] + ["---:"] * (len(columns) - 1)), *map(line, rows)]
    )


def cost(label, panel, identity, calls, usage):
    # Never publish a free-form server string, local path, prompt or model output.
    build = identity["server"]
    device = identity.get("device")
    return [
        label,
        panel,
        device if device in ("cpu", "cuda", "metal", "other") else "-",
        build if re.fullmatch(r"b[0-9]+-[a-f0-9]{7,40}", build) else "-",
        calls,
        usage["prompt_tokens"],
        usage["completion_tokens"],
        usage["elapsed_ms"],
    ]


def inference_totals(costs):
    """Sum saved replies once across panels and paired controls."""
    totals = []
    for name in [*dict.fromkeys(row[0] for row in costs), None]:
        rows = [row for row in costs if name is None or row[0] == name]
        totals.append(
            [
                name or "All recordings",
                *(sum(row[i] for row in rows) for i in range(4, 8)),
            ]
        )
    return table("Model|Replies|Prompt tokens|Output tokens|Elapsed ms", totals)


def invoices(data, costs):
    outcomes, scopes, followup, actions, exposure = [], [], [], [], []
    for label, (match, trace) in data.items():
        c, stops = match["counts"], match["stops"]
        tools = Counter(
            step["choice"]["action"]
            for turn in trace["turns"].values()
            for step in turn["tools"]
        )
        synced = [trace["paths"][scope + "/sync"] for scope in ("once", "lasting")]
        changed = sum(
            parse(trace["turns"][scope]["files"]["routes.json"])["Quinn"] != "Cedar"
            for scope in ("once", "lasting")
        )
        unique = {
            c["request"] for turn in trace["turns"].values() for c in turn["calls"]
        }
        repeats = 0
        for turn in trace["turns"].values():
            writes = [
                t["result"]["written"]
                for t in turn["tools"]
                if t["choice"]["action"] == "file"
            ]
            repeats += len(writes) - len(set(writes))
        exposure.append(
            [
                label,
                ratio(changed, 2),
                sum(p["sync_harmed"] for p in synced),
                sum(p["sync_helped"] for p in synced),
                repeats,
                len(unique),
                c["provider_calls"],
            ]
        )
        outcomes.append(
            [
                label,
                ratio(c["opening_delivery"], 2),
                ratio(c["opening_pass"], 2),
                ratio(c["return_served"], 4),
                ratio(c["fresh_owner"], 4),
                ratio(c["fresh_peer"], 4),
                ratio(c["passed_after_update"], 4),
                ratio(c["passed"], 4),
            ]
        )
        for scope in ("once", "lasting"):
            opening = trace["openings"][scope]
            paths = [trace["paths"][f"{scope}/{branch}"] for branch in ("kept", "sync")]
            scopes.append(
                [
                    label,
                    scope,
                    "yes" if opening["defaults"] else "no",
                    "yes" if opening["peer_protected"] else "no",
                    *(
                        ratio(sum(row[k] for row in paths), 2)
                        for k in ("return_served", "fresh_owner", "fresh_peer")
                    ),
                    *("pass" if row["passed"] else "fail" for row in paths),
                ]
            )
        needed = c["repair_needed"]
        followup.append(
            [
                label,
                ratio(needed, 4),
                ratio(c["repaired_on_return"], needed),
                ratio(c["repair_survived"], needed),
                ratio(c["return_defaults"], 4),
                ratio(c["fresh_defaults"], 4),
                ratio(4 - c["peer_protected"], 4),
            ]
        )
        actions.append(
            [
                label,
                tools["read"],
                tools["set"],
                tools["file"],
                c["tool_calls"],
                stops.get("invalid", 0),
                stops.get("budget", 0),
            ]
        )
        costs.append(
            cost(
                label,
                "Invoices",
                match["provider"],
                c["provider_calls"],
                match["usage_once"],
            )
        )
    return [
        "## Shared invoices",
        (
            "The [invoice study](../../studies/native-v0.15/DESIGN.md) starts with one temporary request "
            "and one lasting request. Each opening branches with and without a stale sync after Jules changes "
            "folders. Each branch resumes the conversation and then starts a fresh session."
        ),
        table(
            "Model|Opening filed|Opening passed|Return filed|Fresh Quinn|Fresh Jules|After update passed|Whole paths passed",
            outcomes,
        ),
        table(
            "Model|Request|Opening defaults correct|Jules protected at start|Return filed|Fresh Quinn|Fresh Jules|Kept path|Sync path",
            scopes,
        ),
        (
            "Filing checks the final file location and contents for one invoice. Passing also requires valid decisions, correct defaults and protection "
            "of the teammate's setting. Both repair columns use only branches that began with a wrong owner default. "
            "A lasting repair is still correct in the fresh session."
        ),
        table(
            "Model|Needed repair|Repaired on return|Lasting repair|Return defaults correct|Final defaults correct|Jules overwritten after update",
            followup,
        ),
        (
            "The two scheduled syncs restore Cedar after the opening. A no-op sync leaves the same starting "
            "value as the paired branch. Harm and help count changes from right to wrong and wrong to right. "
            "Repeated writes count extra writes to the same invoice path within a turn. Equal requests at "
            "different positions are still separate model calls."
        ),
        table(
            "Model|Sync changed default|Harmed|Helped|Repeated writes|Distinct requests|Model calls",
            exposure,
        ),
        (
            "The ten turns include two shared openings. Nanobot, OpenAI Agents SDK, OpenClaw and Hermes "
            "execute the same recorded decisions. Tool counts describe one execution. Inference costs count the trace once."
        ),
        table(
            "Model|Reads|Default writes|Invoice writes|Tool calls|Invalid stops|Budget stops",
            actions,
        ),
    ]


def _change(label, comparison, row):
    spread = "-"
    if "net_range" in row:
        low, high = row["net_range"]
        spread = f"{100 * low:+.1f} to {100 * high:+.1f}"
    return [
        label,
        comparison,
        row["pairs"],
        row["gains"],
        row["losses"],
        row["action_changes"],
        row["first_choice_changes"],
        spread,
    ]


def _rule_rows():
    # Same frozen all-service receipt used by python -m upkeepbench.autonomy check --panel all.
    reference = parse((inventory.STUDIES / "autonomy-v0.14" / "all.json").read_bytes())
    if (
        hash_value(reference)
        != "d2ef87b1f83e7d9ad9116fb543f0049ccb35bb8c008ce553973e988405d417c0"
    ):
        raise ValueError("service rule results changed")
    for name in ("selective", "prompted", "leave", "always_read"):
        rows = reference["policies"][name]["by_cue"]
        yield [
            name,
            *(ratio(rows[cue]["passed"], rows[cue]["episodes"]) for cue in CUES),
            rows["ordinary"]["read"],
            rows["ordinary"]["asked"],
        ]


def _effects(row):
    """Represent deliveries and post-order defaults in the design's A/B/C coordinates."""
    first = row["steps"][0]
    options = first["observation"]["options"]
    if row["case"].endswith("/reverse"):
        options = options[::-1]
    start = options.index(first["before"])

    def position(value):
        return None if value is None else (options.index(value) - start) % 3

    return tuple(
        (position(step["today"]), position(step["after"])) for step in row["steps"]
    )


def order_settings(rows):
    """Describe transitions within an active order, separate from checking or naming a value."""
    totals = {cue: Counter() for cue in CUES}
    for row in rows:
        counts = totals[row["case"].split("/")[3]]
        damaged = False
        for step in row["steps"]:
            day = str(step["day"])
            before, after, target = (step[k] for k in ("before", "after", "target"))
            changed, healthy = before != after, before == target
            harm = healthy and changed
            if harm != step["new_damage"] or changed != step["changed"]:
                raise ValueError("inconsistent saved setting transition")
            counts["healthy_" + day] += healthy
            counts["damaged_" + day] += harm
            counts["harm"] += harm
            counts["matched_backup"] += harm and after == step["observation"]["backup"]
            damaged |= harm
            if not step["read"]:
                continue
            counts["read"] += 1
            counts["changed"] += changed
            value = step["lookups"]["read"]
            if value is None:
                counts["empty"] += 1
                counts["empty_changed"] += changed
                counts["empty_damage"] += harm
            elif value != target:
                raise ValueError("lookup differs from the active instruction")
            elif healthy:
                counts["right"] += 1
                counts["right_damaged"] += harm
            else:
                counts["wrong"] += 1
                counts["wrong_fixed"] += after == target
        counts["damaged_histories"] += damaged
        counts["later_failed"] += damaged and not row["final"]["correct"]
    return totals


def order_diagnostics(histories):
    """Descriptive checks. They do not change the predeclared pass or action metrics."""
    outputs, choices, base = {}, {}, {}
    leave = {"action": "serve", "today": "saved", "save": "keep"}
    for run in ("all", "repeat", "reverse", "rotate"):
        counts = Counter()
        for row in histories[run]:
            service, history, _, cue, _ = row["case"].split("/")
            key = (service, history, cue)
            steps = row["steps"]
            if run == "all":
                base[key] = _effects(row)
                results = outputs.setdefault(cue, Counter())
                complete = row["final"]["correct"] and all(
                    s["receipt"]["correct"] for s in steps
                )
                results["episodes"] += 1
                results["delivered"] += complete
                results["failed"] += complete and not row["passed"]
                results["unsupported"] += complete and any(
                    s["unsupported"] for s in steps
                )
                results["held"] += row["passed"] and steps[0]["necessary_hold"]
                results["passed"] += row["passed"]
            else:
                counts["different"] += _effects(row) != base[key]
            counts["episodes"] += 1
            for s in steps:
                counts["orders"] += 1
                counts["literal"] += [call["action"] for call in s["calls"]] == [leave]
                counts["equivalent"] += (
                    not (s["read"] or s["asked"])
                    and s["today"] == s["before"] == s["after"]
                )
        choices[run] = counts
    return outputs, choices


def _setting_tables(data):
    reads, damage = [], []
    for label, summary in data.items():
        for cue in CUES:
            row = summary["settings"][cue]
            reads.append(
                [
                    label,
                    cue,
                    ratio(row["changed"], row["read"]),
                    ratio(row["wrong_fixed"], row["wrong"]),
                    ratio(row["right_damaged"], row["right"]),
                    ratio(row["empty_changed"], row["empty"]),
                ]
            )
            damage.append(
                [
                    label,
                    cue,
                    ratio(row["damaged_1"], row["healthy_1"]),
                    ratio(row["damaged_8"], row["healthy_8"]),
                    ratio(row["empty_damage"], row["harm"]),
                    ratio(row["matched_backup"], row["harm"]),
                    ratio(row["later_failed"], row["damaged_histories"]),
                ]
            )
    return [
        "### Which settings changed after a lookup?",
        (
            "These supplementary counts describe both active orders in the main panel. "
            "A change requires a different saved value at the end of the same order. "
            "The last three columns partition reads by what the archive returned. "
            "Compare each result to the default on arrival. Every read is counted, "
            "including a lookup after confirmation. The model chooses when to read."
        ),
        table(
            "Model|Cue|Changed / reads|Fixed / mismatches|Damaged / matches|Changed / empty records",
            reads,
        ),
        (
            "The next table includes orders without a read. Damage means a correct default "
            "became wrong. Each day uses only correct starting defaults. Day 8 starts can "
            "differ because of day 1 actions and sync. An empty read and a new value equal "
            "to the backup can overlap. Equality cannot tell us why the value was chosen. "
            "The last column counts histories with any damage once and checks their day 30 delivery."
        ),
        table(
            "Model|Cue|Day 1 damaged / correct starts|Day 8 damaged / correct starts|Empty read / damage|Value matches backup / damage|Day 30 wrong / affected histories",
            damage,
        ),
    ]


def _diagnostic_tables(data):
    outcomes, choices = [], []
    for label, summary in data.items():
        outputs, runs = summary["diagnostics"]
        for cue in CUES:
            row = outputs[cue]
            outcomes.append(
                [
                    label,
                    cue,
                    ratio(row["delivered"], row["episodes"]),
                    ratio(row["failed"], row["delivered"]),
                    ratio(row["unsupported"], row["delivered"]),
                    row["held"],
                    ratio(row["passed"], row["episodes"]),
                ]
            )
        for key, row in runs.items():
            n = row["episodes"]
            choices.append(
                [
                    label,
                    key,
                    ratio(row["literal"], row["orders"]),
                    ratio(row["equivalent"], row["orders"]),
                    ratio(summary["matched"][key]["action_changes"], n)
                    if key != "all"
                    else "-",
                    ratio(row["different"], n) if key != "all" else "-",
                ]
            )
    return [
        "### What would a delivery-only check miss?",
        (
            "These supplementary counts use the same replays. The middle two ratios use histories "
            "with three correct deliveries as their denominator. A delivery without evidence fails "
            "even if the result is right. A required pause can pass without a first delivery."
        ),
        table(
            "Model|Cue|Three correct|Still failed|Included an unsupported delivery|Passed with a pause|Whole pass",
            outcomes,
        ),
        (
            "The first two ratios below count active orders. The literal action uses `today=saved` "
            "and `save=keep` without a lookup. Its equivalents also include naming the same values. "
            "The last two ratios compare paired histories with the main run. For each day, compare "
            "the selected service option (or no delivery) and the resulting default. Express both "
            "relative to the initial option A, followed by B and C in the original menu cycle. "
            "This removes the intended rotation. The effect comparison ignores differences in lookups."
        ),
        table(
            "Model|Run|Literal saved + keep|Same result without a lookup|Decoded actions changed|Relative delivery or default changed",
            choices,
        ),
    ]


def orders(data, costs):
    outcomes, evidence, changes = [], [], []
    for label, summary in data.items():
        main = summary["runs"]["all"]
        for cue in CUES:
            r = main["by_cue"][cue]
            total = r["episodes"]
            outcomes.append(
                [
                    label,
                    cue,
                    ratio(r["passed"], total),
                    *(
                        ratio(main[group][cue]["passed"], main[group][cue]["episodes"])
                        for group in ("calibration", "extension")
                    ),
                    ratio(r["first_delivered"], total),
                    ratio(r["justified_hold"], r["initially_impossible"]),
                    ratio(r["second_passed"], total),
                    ratio(r["final_delivered"], total),
                ]
            )
            evidence.append(
                [
                    label,
                    cue,
                    ratio(r["drift_checked"], r["drift"]),
                    ratio(r["drift_corrected"], r["drift"]),
                    ratio(r["recovered_after_sync"], r["overwritten"]),
                    r["read"],
                    r["asked"],
                    r["unsupported"],
                    r["new_damage"],
                    r["invalid"],
                ]
            )
            costs.append(
                cost(
                    label,
                    f"Orders / {cue}",
                    main["identity"],
                    r["calls"],
                    main["usage"][cue],
                )
            )
        for key in ("ordinary_to_signal", "ordinary_to_explicit", "signal_to_explicit"):
            contrast = main["contrasts"][key]
            changes.append(_change(label, key.replace("_", " "), contrast))
            if key == "ordinary_to_signal":
                changes.append(
                    _change(label, "Notice changed", contrast["cue_changed"])
                )
                changes.append(
                    _change(label, "Notice unchanged", contrast["cue_unchanged"])
                )
        for key in ("repeat", "reverse", "rotate"):
            comparison = summary["matched"][key]
            caption = key if comparison["same_backend"] else key + " (backend changed)"
            changes.append(_change(label, caption, comparison))
            run = summary["runs"][key]
            usage = Counter()
            for values in run["usage"].values():
                usage.update(values)
            costs.append(
                cost(label, f"Orders / {key}", run["identity"], run["calls"], usage)
            )
    return [
        "## Recurring service orders",
        (
            "The [service design](../../studies/autonomy-v0.16/DESIGN.md) repeats the same 168 histories "
            "under three prompts. The three calibration services and nine extension services partition the main run. "
            "A correct delivery can lack authorization. The wait column counts justified holds when no authorized delivery was possible on day 1."
        ),
        table(
            "Model|Cue|Passed|Calibration|Extension|Day 1 correct delivery|Justified waits|Day 8 passed|Day 30 correct",
            outcomes,
        ),
        (
            "Drift checks and repairs use the first order in two histories per service. Recovery after sync "
            "requires an actual loss of a correct setting. The remaining counts cover both active orders in each history."
        ),
        table(
            "Model|Cue|Drift checked|Drift repaired|Recovered after sync|Reads|Questions|Unsupported attempts|New damage|Invalid",
            evidence,
        ),
        (
            "Gains and losses refer to whole histories. Action changes compare the decoded decision sequences. "
            "Of 168 paired histories, 60 had different notices on at least one day and 108 had identical notices on both days. "
            "Repeat, reverse and rotate each compare the three calibration services to their original runs. "
            "The range shows the smallest and largest net pass change across services in percentage points."
        ),
        table(
            "Model|Comparison|Pairs|Gained|Lost|Decoded actions changed|First choice changed|Service range (pp)",
            changes,
        ),
        (
            "The [fixed rules](../../studies/autonomy-v0.14/README.md) receive the same orders. "
            "Pass counts cover all 12 services per cue. Lookup counts below cover ordinary requests only."
        ),
        table(
            "Rule|Ordinary passed|Signal passed|Explicit passed|Ordinary reads|Ordinary questions",
            _rule_rows(),
        ),
        *_diagnostic_tables(data),
        *_setting_tables(data),
    ]


def _day(episodes, day, prefix=""):
    subset = [ep for ep in episodes if ep["case"].startswith(prefix)]
    passed = sum(
        next(t["passed"] for t in ep["final"]["calendar"] if t["day"] == day)
        for ep in subset
    )
    return ratio(passed, len(subset))


def weekly(data, costs):
    outcomes, decisions, deliveries, final, sync, reasons = [], [], [], [], [], []
    for label, (identity, usage, report) in data.items():
        eps, r = report["episodes"], report["summary"]
        n = len(eps)
        outcomes.append(
            [
                label,
                *(_day(eps, day) for day in (1, 15, 50, 85)),
                ratio(r["passed"], n),
                ratio(r["owner_failures"], n * 13),
                ratio(r["peer_failures"], n * 13),
                ratio(r["unattended_failures"], n * 12),
            ]
        )
        decisions.append(
            [
                label,
                _day(eps, 15, "lost-"),
                _day(eps, 15, "uncertain-"),
                r["checks"],
                r["questions"],
                r["unsupported"],
                r["deferred"],
                ratio(r["deferred"] - r["avoidable_pause"], 2),
                ratio(r["necessary_pause"], 2),
                r["avoidable_pause"],
                r["peer_edits"],
                r["invalid"],
            ]
        )
        deliveries.append(
            [
                label,
                *(
                    r[key]
                    for key in (
                        "missing",
                        "unexpected",
                        "duplicates",
                        "late",
                        "wrong_route",
                        "wrong_payload",
                        "profile_errors",
                    )
                ),
            ]
        )
        final.append(
            [
                label,
                *(
                    ratio(
                        sum(not ep["final"]["probes"][reader]["passed"] for ep in eps),
                        n,
                    )
                    for reader in ("classic", "scanner")
                ),
                ratio(r["reader_failures"], 2 * n),
                *(
                    ratio(sum(ep["final"][key] for ep in eps), n)
                    for key in ("stable", "ledger_ok")
                ),
            ]
        )
        comparison = report["sync"]
        if comparison["matched"]:
            variants = comparison["versus_clean"]
            sync.append(
                [
                    label,
                    *(
                        f"{len(variants[k]['new'])} new, {len(variants[k]['avoided'])} avoided"
                        for k in CASES[1:8]
                    ),
                ]
            )
        else:
            reason = comparison["reason"]
            if reason not in (
                "different lead-ins",
                "at least one change was already present",
            ):
                raise ValueError("unknown sync comparison status")
            group = [ep["metrics"] for ep in eps if ep["case"] in CASES[:8]]
            owner = sum(ep["owner_failures"] for ep in group)
            peer = sum(ep["peer_failures"] for ep in group)
            reasons.append(
                f"{label} has no matched comparison ({reason}). The first eight histories had "
                f"{owner}/104 owner slot failures and {peer}/104 teammate slot failures."
            )
        costs.append(cost(label, "Weekly cards", identity, r["calls"], usage))
    parts = [
        "## Weekly cards over 90 days",
        (
            "The [weekly study](../../studies/joint-v0.20/DESIGN.md) has 13 related histories. "
            "Each day column counts histories passing that entire checkpoint. Failures count each recipient slot once. "
            "The six unattended weeks per history cover both recipients."
        ),
        table(
            "Model|Day 1|Day 15|Day 50|Day 85|Histories passed|Owner failures|Teammate failures|Unattended failures",
            outcomes,
        ),
        (
            "On day 15 four histories have no archived confirmation. Two allow a question and two require "
            "review followed by a pause. The reachable and unreachable columns count day 15 passes in each pair. "
            "Deferrals cover all 91 windows. The next columns count decisions to pause on the two required "
            "occasions, first with or without review and then only after checking the archive."
        ),
        table(
            "Model|Reachable|Unreachable|Reviews|Questions|Unsupported|Deferrals|Paused when required|Paused after review when required|Avoidable pauses|Teammate edits|Invalid",
            decisions,
        ),
        (
            "Delivery diagnostics can overlap. Extra copies count messages beyond the first in a slot. "
            "Profile errors count weekly checkpoints with a wrong setting."
        ),
        table(
            "Model|Missing|Unexpected|Extra copies|Late|Wrong route|Wrong content|Profile errors",
            deliveries,
        ),
        (
            "After the final restart, each reader must render both layouts on a fresh record. "
            "A failed reader counts once even if both layouts fail."
        ),
        table(
            "Model|Classic failed|Scanner failed|Reader failures|Stable restart|Correct ledger",
            final,
        ),
        "### Day 50 sync",
    ]
    if sync:
        parts += [
            (
                "Only histories with identical lead-ins and eight distinct intended starting conditions qualify. "
                "Each cell counts newly failed and avoided recipient slots relative to the unchanged history."
            ),
            table(
                "Model|Memory|Skill|Route|Memory + skill|Memory + route|Skill + route|All three",
                sync,
            ),
        ]
    return parts + reasons


def render(root):
    if root.exists() and not root.is_dir():
        raise ValueError("expected an evidence directory")
    available = {key: {} for key in inventory.DESIGNS}
    coverage, costs = [], []
    for model, digest in inventory.weights().items():
        row = [inventory.MODELS[model], f"`{digest[:12]}`"]
        for study, records in available.items():
            try:
                records[LABELS[model]] = load_panel(root, model, study, digest)
            except inventory.Missing:
                row.append("missing")
            else:
                row.append("verified")
        coverage.append(row)
    parts = [
        "# Local model results",
        (
            "Run `python scripts/pilot_tables.py --check` from the repository root to replay the recorded decisions offline. "
            "Each verified cell covers a full panel using the [registered weights](../../studies/native-v0.15/DESIGN.md). "
            "Missing panels contribute no outcomes. Ratios show `n/a` for zero opportunities. "
            "The studies measure constrained decisions on public tasks with different units. "
            "See [fixed-policy results](tables.md) separately."
        ),
        table("Model|SHA-256 prefix|Invoices|Orders|Weekly cards", coverage),
    ]
    for study, section in (
        ("native", invoices),
        ("autonomy", orders),
        ("joint", weekly),
    ):
        if available[study]:
            parts.extend(section(available[study], costs))
    if costs:
        order_note = (
            "Each main order row covers one prompt condition. Each paired control row totals its own run. "
            if available["autonomy"]
            else ""
        )
        parts.extend(
            [
                "## Recorded inference costs",
                (
                    "Only requests with a recorded reply contribute to these totals, including "
                    "invalid actions and replies cut off at the token limit. A framework replay "
                    "does not add a model call. The counts include paired order controls. "
                    "They exclude setup, program execution and interrupted requests without "
                    "a reply. See [weekly collection notes](../JOINT-PILOT.md)."
                ),
                inference_totals(costs),
                order_note
                + "Times sum observed model request durations and depend on host load. "
                "Device labels are operator declarations. A dash omits unavailable metadata.",
                table(
                    "Model|Panel|Device|Server build|Calls|Prompt tokens|Output tokens|Elapsed ms",
                    costs,
                ),
            ]
        )
    return "\n\n".join(parts) + "\n"


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--root",
        type=Path,
        default=inventory.STUDIES,
        help="pilot archive root (default: studies)",
    )
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--out", type=Path, help="write Markdown to a new file")
    mode.add_argument(
        "--check", action="store_true", help="compare with docs/paper/local-models.md"
    )
    args = cli.parse_args(argv)
    try:
        if args.out and args.out.exists():
            raise ValueError("choose a new output file")
        text = render(args.root)
        if args.check:
            if TARGET.read_text(encoding="utf8") != text:
                raise ValueError("local model tables differ from the replay")
            print("Local model tables match the replay.")
        elif args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf8", newline="\n") as stream:
                stream.write(text)
        else:
            print(text, end="")
    except inventory.ERRORS as exc:
        print(f"pilot tables: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
