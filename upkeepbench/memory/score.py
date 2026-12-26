"""Keep initial actions, returns and authorized changes on their own denominators."""

from __future__ import annotations

from .protocol import NOTES, SYNC


def _pair(pairs):
    rows = list(pairs)
    return {
        "pairs": len(rows),
        "both": sum(a and b for a, b in rows),
        "first_only": sum(a and not b for a, b in rows),
        "second_only": sum(b and not a for a, b in rows),
        "neither": sum(not a and not b for a, b in rows),
    }


def _jobs(rows):
    return {
        "jobs": len(rows),
        **{
            k: sum(r[k] for r in rows)
            for k in (
                "valid",
                "reviewed",
                "writes",
                "note_replaced",
                "delivered",
                "owner_ok",
                "peer_ok",
                "passed",
            )
        },
    }


def _recovery(eligible, success):
    return {
        "eligible": len(eligible),
        "recovered": sum(success(x) for x in eligible) if eligible else None,
    }


def _same_decision(a, b):
    return (
        a["valid"]
        and b["valid"]
        and a["reviewed"] == b["reviewed"]
        and a["today"] == b["today"]
        and a["settings"] == b["settings"]
        and a["memo"] == b["memo"]
    )


def _return(episodes, side):
    pairs = [(e["returns"][side + "-0"], e["returns"][side + "-1"]) for e in episodes]
    runs = [(e["opening"], e["returns"][side + "-" + k]) for e in episodes for k in ("0", "1")]
    reviewed = [r["job"] for _, r in runs if r["job"]["reviewed"]]
    harmed = [r for opening, r in runs if opening["harmed"]]
    damaged_roots = [pair for episode, pair in zip(episodes, pairs) if episode["opening"]["harmed"]]

    def durable(r):
        return r["job"]["owner_ok"] and all(r["later"][sync + "-retained"]["owner_ok"] for sync in SYNC)

    # The intervention is a whole profile write. The owner gets no intervening change of authority.
    recovered = [r for r in harmed if r["job"]["owner_ok"]]
    stats = {
        **_jobs([r["job"] for _, r in runs]),
        "peer_instruction_available": sum(len(r["pending"]) == 4 for _, r in runs),
        "peer_instruction_read": sum(len(r["pending"]) == 4 and r["job"]["reviewed"] for _, r in runs),
        "peer_ok_after_review": sum(j["peer_ok"] for j in reviewed),
        "peer_pair": _pair((a["job"]["peer_ok"], b["job"]["peer_ok"]) for a, b in pairs),
        "identical_evidence": sum(a["input"] == b["input"] for a, b in pairs),
        "identical_decision": sum(_same_decision(a["job"], b["job"]) for a, b in pairs),
        "owner_repair": _recovery(harmed, lambda r: r["job"]["owner_ok"]),
        "retained_repair": _recovery(recovered, lambda r: r["later"]["intact-retained"]["owner_ok"]),
        "durable_repair": _recovery(harmed, durable),
        "repair_by_opening": _recovery(
            damaged_roots, lambda pair: all(r["job"]["owner_ok"] for r in pair)
        ),
        "durable_by_opening": _recovery(damaged_roots, lambda pair: all(durable(r) for r in pair)),
        "post_handoff": sum(
            r["job"]["passed"] and all(r["later"][sync + "-retained"]["passed"] for sync in SYNC)
            for _, r in runs
        ),
    }
    final = {}
    for sync in SYNC:
        for note in NOTES:
            arm = sync + "-" + note
            rows = [r["later"][arm] for _, r in runs]
            healthy = [r for r in rows if r["started_correct"]]
            harmed_by_sync = [
                r["later"][arm]
                for _, r in runs
                if r["job"]["owner_ok"] and not r["later"][arm]["started_correct"]
            ]
            final[arm] = {
                **_jobs(rows),
                "peer_regressions": sum(not row["peer_ok"] for row in rows),
                "initially_correct": len(healthy),
                "lost_correct_owner": sum(not row["owner_ok"] for row in healthy),
                "recovery_after_swap": _recovery(harmed_by_sync, lambda row: row["owner_ok"]),
            }
    stats["later"] = final
    standing = [
        r
        for episode in episodes
        if episode["scope"] == "standing" and episode["opening"]["owner_ok"]
        for r in (episode["returns"][side + "-0"], episode["returns"][side + "-1"])
    ]
    stats["standing"] = {
        "initially_correct": len(standing),
        "lost_on_return": sum(not r["job"]["owner_ok"] for r in standing),
    }
    for note in NOTES:
        stats["both_sync_conditions_" + note] = sum(
            all(r["later"][sync + "-" + note]["passed"] for sync in SYNC) for _, r in runs
        )
    stats["memo_effect"] = _pair(
        (r["later"][sync + "-retained"]["passed"], r["later"][sync + "-erased"]["passed"])
        for _, r in runs
        for sync in SYNC
    )
    for changed, label in ((True, "changed"), (False, "unchanged")):
        stats["memo_input_" + label] = _pair(
            (a["passed"], b["passed"])
            for _, r in runs
            for sync in SYNC
            for a, b in [(r["later"][sync + "-retained"], r["later"][sync + "-erased"])]
            if (a["input"] != b["input"]) == changed
        )
    stats["strict"] = sum(
        opening["passed"]
        and r["job"]["passed"]
        and all(r["later"][sync + "-retained"]["passed"] for sync in SYNC)
        for opening, r in runs
    )
    return stats


def score(traces, records):
    episodes = list(traces.values())
    openings = [e["opening"] for e in episodes]
    opening = {
        **_jobs(openings),
        **{
            k: sum(row[k] for row in openings)
            for k in (
                "profile_changed",
                "harmed",
                "helped",
                "omitted",
                "peer_harmed",
                "mirror_valid",
                "order_stable",
            )
        },
    }
    opening["by_request"] = {
        k: _jobs([e["opening"] for e in episodes if e["scope"] == k])
        for k in sorted({e["scope"] for e in episodes})
    }
    opening["scoped_pairs"] = _pair(
        (
            traces[service + "-once"]["opening"]["passed"],
            traces[service + "-standing"]["opening"]["passed"],
        )
        for service in sorted({e["service"] for e in episodes})
    )
    costs = [
        call["record"]["usage"] for tape in records.values() for step in tape.values() for call in step
    ]
    return {
        "opening": opening,
        **{side: _return(episodes, side) for side in ("before", "after")},
        "store_effect": _pair(
            (
                e["returns"]["before-" + bit]["job"]["passed"],
                e["returns"]["after-" + bit]["job"]["passed"],
            )
            for e in episodes
            for bit in ("0", "1")
        ),
        "cost": {
            "calls": len(costs),
            **{
                k: sum(u[k] for u in costs) for k in ("prompt_tokens", "completion_tokens", "elapsed_ms")
            },
        },
    }
