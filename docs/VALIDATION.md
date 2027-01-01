# Does a maintenance score predict trouble after delivery?

[中文](VALIDATION.zh-CN.md) · [Case intake](INTAKE.md) · [Paired estimates](ANALYSIS.md)

A first order can succeed even when the assistant leaves a broken default behind. This protocol compares the predicted risk of later trouble from the first order alone with risk from the full maintenance assessment. Both forecasts must be available before follow-up begins. The outcome comes from a separate, authorized review of what happened later.

## Prospective workflow

Conduct real follow-up in a **restricted directory outside the public repository**. Install the frozen wheel as in the [reproduction guide](REPRODUCTION.md) and use its virtual environment's Python below. Keep predictions, individual outcomes and the opening in this restricted directory. Each cohort has one cutoff and one follow-up window. The [public handoff exercise](RELEASE.md) needs no private data.

1. The custodian records permission, removes identifying details and assigns stable event and root tokens. Group related events under the same root before looking at results. Use a single event for retries or multiple reports of the same incident.
2. Freeze the cohort, probability mappings and a constant reference forecast for each endpoint. Retain the public receipt with an independent party before observing outcomes. A local date or digest cannot certify the time of that handoff. A follow-up cohort may differ from a blind evaluation cohort. Review event and root overlap with development, calibration and blind evaluation separately.
3. After the window closes, have a reviewer assess the outcomes without seeing the forecasts. Run `evaluate` and then `verify` locally. Keep raw files and the opening with the custodian.
4. Review small-cell disclosure risk before sharing any aggregates. The recipient needs only the original receipt and summary for `check`.

```sh
python -I -m upkeepbench.validation freeze predictions.json --receipt forecast.json --opening opening.json
python -I -m upkeepbench.validation evaluate predictions.json outcomes.json --receipt forecast.json --opening opening.json --out followup.json
python -I -m upkeepbench.validation verify predictions.json outcomes.json followup.json --receipt forecast.json --opening opening.json
python -I -m upkeepbench.validation check followup.json --receipt forecast.json
```

The two output commands create new files. `opening.json` contains a private random nonce. Public files contain aggregate counts, scores and digests. The command line prints a short aggregate receipt. Only `forecast.json` and `followup.json` belong in the review packet after disclosure review and permission.

## Input contract

Use the structure in the constructed example below. The analyst supplies a predeclared mapping from each metric to risk. A raw pass indicator needs its direction reversed if used as a hard failure forecast. Keep future labels out of the metrics, their calibration and the reference forecast.

| Field | Interpretation |
| --- | --- |
| `kind` | Use `constructed` for arithmetic exercises. `followup` declares a locally authorized cohort. Both input files must agree. |
| `benchmark_version` | Must equal the installed `upkeepbench.__version__`. Keep that version for later verification. |
| `protocol_id` | Use `upkeepbench.release.current_protocol()`. The plan, frozen receipt and public report must agree with the installed protocol, even for builds that share a version number. |
| `cohort_sha256` | The `sha256` from a retained [intake commitment](INTAKE.md), or a separately frozen cohort digest. The reviewer checks the mapping of eligible cases to events and roots. |
| `rules_sha256` | Digest of the frozen protocol, including versioned predictors, calibration, baseline, exclusions, outcome definitions and grouping rules. |
| `permission_sha256` and `evidence_sha256` | For follow-up, reference the local permission record and adjudicated evidence respectively. Use 64 lowercase hexadecimal digits. Keep both records local. |
| `independence_review_sha256` | Optional digest of the prior sampling and independence assessment. Omit the claim by using `null`. Constructed examples use `null` for all three evidence references. |
| `cutoff`, `horizon_days`, `as_of` | Use UTC calendar dates. Forecasts use information through the cutoff. Count outcomes over the next specified number of full days. The review date must reach the end of this window. Local evaluation rejects a `followup` review date later than the current UTC date. Constructed exercises can use a simulated clock. |
| `event`, `root` | Opaque lowercase tokens of 1–64 characters. Begin with a letter or digit. Underscores and hyphens are allowed. Duplicate event IDs anywhere in either file and unexpected follow-up IDs are rejected. |
| `first` and `full` | Probabilities in [0, 1] for each of the four endpoints. Use `null` for a missing forecast. `baseline` always contains all four probabilities. The risk of any event must lie between the largest individual risk and the sum of the three risks. |

Use `recurrence` for the same failure returning, `rollback` for a decision to revert the delivered change because of that failure, and `rework` for additional corrective work on it. Exclude scheduled tests and unrelated new requirements. Multiple outcomes may apply. The primary endpoint `any` is true if any label is true, false if all three are false and unknown otherwise.

| Observation status | Allowed values for the three labels |
| --- | --- |
| `complete` | Three booleans. A negative requires observation through the end of the window. |
| `partial` | At least one known label and at least one `null`. Each negative still requires full observation for that endpoint. |
| `lost` | Follow-up stopped early. Preserve observed positives. Leave all unresolved labels `null`. |
| `unknown` | All three labels are `null`. A missing record counts separately as `unreported`. |

## Reading the comparison

For each endpoint, `known_first` and `known_full` track coverage separately. Only events with both forecasts and a known label enter all three scores. Compute squared probability error, average events within each root, then weight roots equally. `delta` is the first-order Brier loss minus the full-assessment loss. A positive value favors the full assessment. Check `baseline_brier` as well. Both forecasts can lose to a constant.

`bounds` gives the lowest and highest possible difference over **all events with both predictions**. Each unknown outcome can be zero or one, with the same choice applied to both forecasts. This includes roots with no observed outcomes. Missing forecasts stay outside the bounds. When coverage differs, discuss which events were missed. With no comparable observations, losses and the difference are `null`.

The observed `delta` can fall outside `bounds` when an entire root is missing. The observed score leaves that root out. The bounds restore its weight and vary the unknown outcomes.

The three component endpoints are descriptive. For `any`, a statistical interval requires complete paired coverage, both outcome classes, varying root differences and a prior independence review. The [analysis policy](ANALYSIS.md) also withholds intervals below 20 roots. This existing reporting convention gives no assurance of adequate precision and imposes no acceptance quota. The 95% percentile interval uses 5,000 root resamples with seed 2200.

## Public and local verification

For one observed event, the Brier loss reveals the forecast up to rounding. The probability equals the square root of the loss for a negative label, and one minus that root for a positive label. In each arm the risk of `any` must be at least the highest component risk and no greater than their sum. For example, a rollback risk of one cannot coexist with zero risk of any problem. Missing labels can still constrain the two forecasts through the width and midpoint of `bounds`. Consider this disclosure risk before sharing a small report.

Across events the checker uses bounds on mean losses and risks. It accounts for how missing labels change the weight of a root. Two endpoints can have the same number of observations on different events, so their counts alone cannot establish that the forecasts are comparable event by event.

`check_summary(report, receipt=receipt)` checks the schemas, digests, version, protocol, coverage, composite labels and score constraints. Keep JSON numbers at their original precision. Round only for display. With one positive among three events in two roots, the equal-root rate must be 0.25 or 0.5, depending on the size of the positive event's root. Bounds on root sizes also constrain interval endpoints. A percentile interval can exclude its point estimate.

The public checks are necessary conditions. They cannot reconstruct individual root sizes or bootstrap draws. Follow-up receipts carry salted commitments to permission and any declared independence review, and the report commits to the adjudication evidence. These fields are null for constructed exercises. Dates and source references stay local. `verify(plan, outcomes, receipt=receipt, nonce=nonce, report=report)` reopens the commitments and reconstructs the results. A sender can recompute a self-consistent summary. Reviewers still need to establish authorization, prior registration, sampling, event identity, independence, outcome quality and applicability. Every report keeps `review_required` true.

## Constructed arithmetic exercise

One root contains two positive events and the other contains one negative. Counting every event equally would give an improvement of one third. Equal root weights give a tie, and the constant reference scores better than either forecast.

```python
from secrets import token_hex
from upkeepbench import __version__, validation as v
from upkeepbench.release import current_protocol

def risk(p):
    return dict.fromkeys(("any", "recurrence", "rollback", "rework"), p)

# Constructed arithmetic exercise only. No field records or files.
plan = {
    "schema": v.PLAN, "kind": "constructed", "benchmark_version": __version__,
    "protocol_id": current_protocol(),
    "cohort_sha256": "a" * 64, "rules_sha256": "b" * 64,
    "permission_sha256": None, "independence_review_sha256": None,
    "cutoff": "2026-01-01", "horizon_days": 7, "baseline": risk(0.5),
    "predictions": [
        {"event": e, "root": r, "first": risk(0), "full": risk(1)}
        for e, r in [("a", "x"), ("b", "x"), ("c", "y")]
    ],
}
nonce = token_hex(32)
receipt = v.freeze(plan, nonce=nonce)
outcomes = {
    "schema": v.OUTCOMES, "kind": "constructed", "freeze_sha256": receipt["sha256"],
    "as_of": "2026-01-08", "evidence_sha256": None,
    "observations": [
        {"event": e, "status": "complete", "recurrence": e != "c",
         "rollback": False, "rework": False} for e in ("a", "b", "c")
    ],
}
report = v.evaluate(plan, outcomes, receipt=receipt, nonce=nonce)
row = v.check_summary(report, receipt=receipt)["endpoints"]["any"]
assert (row["paired_roots"], row["paired"], row["delta"]) == (2, 3, 0)
assert row["first_brier"] == row["full_brier"] == 0.5
assert row["baseline_brier"] == 0.25
assert row["inference"]["interval"] is None
```
