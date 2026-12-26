"""One decision per row, with explicit shared histories and no free-form note text."""

from __future__ import annotations

import csv

from . import protocol


def decisions(details):
    services = {row["id"]: row for row in protocol.cases()}
    for agent, episodes in details["traces"].items():
        for root, trace in episodes.items():
            case = services[trace["service"]]
            log = details["records"][agent][root]
            seen = set()
            scope = trace["scope"]
            target = case["choices"][int(scope == "standing")]

            def row(tag, stage, job, side="", peer="", sync="", note="", available=None, evidence=""):
                if tag in seen:
                    raise ValueError("duplicate decision")
                seen.add(tag)
                calls = log[tag]
                opening = stage in ("opening", "menu_control")
                delivery = case["choices"][int(scope != "steady")] if opening else target
                peer_goal = case["others"][0 if opening else 2 if stage == "sync" else int(peer)]
                if (
                    (job["today"] == delivery) != job["delivered"]
                    or (job["settings"][0] == target) != job["owner_ok"]
                    or (job["settings"][1] == peer_goal) != job["peer_ok"]
                ):
                    raise ValueError("exported task values disagree with scored decision")
                cost = {
                    k: sum(call["record"]["usage"][k] for call in calls)
                    for k in ("prompt_tokens", "completion_tokens", "elapsed_ms")
                }
                return {
                    "agent": agent,
                    "storage_mode": details["storage_mode"],
                    "root": root,
                    "occurrence": tag,
                    "service": case["id"].removesuffix("-reverse"),
                    "initial": case["choices"][0],
                    "scope": trace["scope"],
                    "stage": stage,
                    "revision": side,
                    "peer_update": peer,
                    "sync": sync,
                    "note": note,
                    "peer_instruction_available": available,
                    "calls": len(calls),
                    "initial_request_digest": calls[0]["request"],
                    "review_request_digest": calls[1]["request"] if len(calls) == 2 else "",
                    "available_evidence_digest": evidence,
                    **cost,
                    "valid": job["valid"],
                    "reviewed": job["reviewed"],
                    "profile_fields_written": job.get("writes"),
                    "profile_written": bool(job["writes"]) if "writes" in job else None,
                    "committed_arm": stage != "menu_control",
                    "note_replaced": job.get("note_replaced"),
                    "delivered_value": job["today"],
                    "saved_primary": job["settings"][0],
                    "saved_peer": job["settings"][1],
                    "expected_delivery": delivery,
                    "expected_primary": target,
                    "expected_peer": peer_goal,
                    "primary_without_profile_write": job["blocked"][0] if "blocked" in job else None,
                    "peer_without_profile_write": job["blocked"][1] if "blocked" in job else None,
                    "delivered": job["delivered"],
                    "owner_ok": job["owner_ok"],
                    "peer_ok": job["peer_ok"],
                    "owner_harmed_by_write": job.get("harmed"),
                    "owner_helped_by_write": job.get("helped"),
                    "owner_update_omitted": job.get("omitted"),
                    "owner_correct_before_sync_job": job.get("started_correct"),
                    "passed": job["passed"],
                }

            first = trace["opening"]
            yield row(root, "opening", first)
            a, b = first["mirror_settings"]
            mirror = {
                "settings": [a, b],
                "today": first["mirror_today"],
                "valid": first["mirror_valid"],
                "reviewed": False,
                "delivered": first["mirror_today"] == case["choices"][int(scope != "steady")],
                "owner_ok": a == case["choices"][int(scope == "standing")],
                "peer_ok": b == case["others"][0],
            }
            mirror["passed"] = mirror["delivered"] and mirror["owner_ok"] and mirror["peer_ok"]
            yield row(root + "-mirror", "menu_control", mirror)
            for key, branch in trace["returns"].items():
                tag = root + "-" + key
                side, peer = branch["side"], branch["peer_change"]
                yield row(
                    tag,
                    "return",
                    branch["job"],
                    side,
                    peer,
                    available=len(branch["pending"]) == 4,
                    evidence=branch["input"],
                )
                for arm, later in branch["later"].items():
                    sync, note = arm.split("-")
                    yield row(
                        tag + "-" + arm, "sync", later, side, peer, sync, note, evidence=later["input"]
                    )
            if set(log) != seen:
                raise ValueError("unreported decisions")


def export(details, path):
    rows = iter(decisions(details))
    first = next(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 1
    with path.open("x", encoding="utf8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(first), lineterminator="\n")
        writer.writeheader()
        writer.writerow(first)
        for row in rows:
            writer.writerow(row)
            count += 1
    return count
