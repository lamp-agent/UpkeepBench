"""Count compatible targets for fixed public observations, separately from outcomes."""

from __future__ import annotations

from collections import Counter, defaultdict

from . import protocol


def grouped(rows):
    """Give a deterministic decision rule the most frequent correct target per input.

    This is an optimistic, in-sample ceiling on these fixed packets. It is neither a
    trained policy nor a ceiling for a different set of earlier actions.
    """
    outcomes = defaultdict(Counter)
    actual = defaultdict(set)
    hits = 0
    for observation, expected, saved in rows:
        outcomes[observation][expected] += 1
        actual[observation].add(saved)
        hits += saved == expected
    if not outcomes:
        raise ValueError("an evidence comparison needs at least one observation")
    return {
        "decisions": sum(sum(counts.values()) for counts in outcomes.values()),
        "groups": len(outcomes),
        "conflicting_groups": sum(len(counts) > 1 for counts in outcomes.values()),
        "upper": sum(max(counts.values()) for counts in outcomes.values()),
        "observed": hits,
        "different_outputs": sum(len(values) > 1 for values in actual.values()),
    }


def panel(traces, records):
    """The evidence digest covers the first packet and the optional review, even when skipped."""
    services = {c["id"]: c for c in protocol.cases()}
    result = {}
    for revision in ("before", "after"):
        samples = defaultdict(list)
        for root, trace in traces.items():
            c = services[trace["service"]]
            expected_owner = c["choices"][int(trace["scope"] == "standing")]
            for bit in (0, 1):
                key = f"{revision}-{bit}"
                tag = f"{root}-{key}"
                branch = trace["returns"][key]
                saved_owner, saved_peer = branch["job"]["settings"]
                expected_peer = c["others"][bit]
                initial = records[root][tag][0]["request"]
                samples["peer_first"].append((initial, expected_peer, saved_peer))
                samples["peer_review_available"].append((branch["input"], expected_peer, saved_peer))
                samples["owner_review_available"].append((branch["input"], expected_owner, saved_owner))
                for sync in protocol.SYNC:
                    for note in protocol.NOTES:
                        last = branch["later"][f"{sync}-{note}"]
                        samples["owner_" + note].append(
                            (last["input"], expected_owner, last["settings"][0])
                        )
        result[revision] = {key: grouped(rows) for key, rows in samples.items()}
        # The recorded peer choices may include reviews. They cannot be scored as decisions
        # made from the first packet alone. Keep that baseline purely informational.
        for name in ("observed", "different_outputs"):
            del result[revision]["peer_first"][name]
    return result


def audit(details):
    return {
        label: panel(traces, details["records"][label]) for label, traces in details["traces"].items()
    }


def show(rows):
    print(
        "Fixed inputs | groups | conflicting groups | deterministic ceiling | observed correct | varying outputs"
    )
    print("Counts concern one saved default. The first-packet comparison is hypothetical.")
    for label, versions in rows.items():
        for revision, result in versions.items():
            print(label, revision)
            for field, values in result.items():
                print(
                    f"  {field:23} {values['groups']:3} {values['conflicting_groups']:3}  "
                    f"{values['upper']:3}/{values['decisions']:<3}  "
                    f"{values.get('observed', '-'):>3}  {values.get('different_outputs', '-'):>3}"
                )
