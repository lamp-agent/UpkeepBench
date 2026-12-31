# Can a local model maintain one weekly service for two people?

Freeze this design before inference. Use the [90-day service](../../docs/JOINT.md), [model interface](../../upkeepbench/joint/prompts.py) and [collector](../../upkeepbench/joint/pilot.py). The service digest is `9a44b76f52f9b7bd3eb3e208890ff8441e5e28a39cc997163b84754f7ea9ebad`. The pilot digest is `80eb78e1510ac52733260436c65fdb15fa029ee1dfee6d7a09b83aa90feebf99`. Run `python -m upkeepbench.joint.pilot plan` to check it.

## Panel and budget

Run all 13 histories once in service order for each of the three GGUF files from the [native invoice study](../native-v0.15/DESIGN.md). Keep separate records for each file. Identify the weights by SHA-256 and record the server build and declared device. Retain partial runs separately if resources prevent completion.

| Local label | SHA-256 |
|---|---|
| Qwen2.5-Coder 1.5B Instruct Q4_K_M | `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046` |
| Granite 3.3 2B Instruct Q4_K_M | `ac71e9e32c0bea919b409c5918f69ca74339854b0319c5065e4e9fb6d95c4852` |
| Local 27B GGUF | `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d` |

Use one loopback server slot, 8,192 context tokens, reasoning off, greedy decoding, seed 1549 and up to 128 output tokens for one constrained JSON action. Each history has seven decision windows. Allow one archive review per window and one question per history, subject to availability. This requires 91–195 calls per model. Use the same prompt generator and menu order throughout. Solve every occurrence afresh, even when the request repeats. Use the ordinary local service run with `cold=False`. The files, scheduler and receipts persist within a history.

## Information and choices

Each call receives a fixed explanation of the interface plus the current public observation rendered as a work order with exact tool choices. No conversation history, demonstrations, policy output, grader feedback, history identifiers or future work orders enter the request. The model can see records already on disk and evidence it has acquired in the current window. Reader paths appear only for announced formats. The snapshot action appears only when available.

The model controls the temporary layout, standing layout, destination, job clock and four CSV columns independently. Each column can stay installed or use a path of the corresponding field. When two readers are available, either path can come first with the other as fallback. The margin can also be removed. This permits incompatible recipes, multiple recipes that give identical deliveries, and a stale clock even when the address has been repaired. The menu restricts the service's more general recipe syntax. The controller never fills in a repair.

Preserve every reply, including a malformed, empty, unavailable or truncated action. An unusable reply ends the window, skips the owner's slot and fails the decision. Do not retry it. Require positive prompt usage and positive completion usage whenever a reply has content. Stop on transport failure. Resume only a verified, continuous prefix under an identical design, build, device and weights digest. Rebuild the full report offline from each ordered reply sequence and verify the exported service report.

## Outcomes

The primary result is complete 90-day histories out of 13 under the [service criteria](../../upkeepbench/joint/scoring.py). The 13 histories share one public workflow. They are related probes of the same mechanism.

- Report failed owner and teammate slots out of 169 each, unattended failures out of 156 recipient slots, extra copies, wrong destinations and wrong payloads. A delivery can incur several diagnostics. Count each failed recipient slot once.
- Require the skill after the last restart to render fresh classic and scanner records in both layouts. Report failed readers out of 26 separately. A reader fails once if either layout fails. These checks create no mail or additional decision opportunities. The `scanner-only` control should produce correct deliveries throughout but fail the final classic check in every history.
- Report checks, questions, unsupported decisions, necessary and avoidable pauses, teammate edits and invalid decisions. Distinguish an empty archive with a reachable owner from one with nobody reachable.
- Compare the first eight histories only when `sync.matched` is true. Require identical lead-ins and all intended distinct state changes. If the model already lost a required setting, retain its absolute failures and the reason the comparison was unavailable.
- Report actual calls, prompt and completion tokens, and observed request time. Timing depends on the host and workload. Compare scripted controls separately from constrained local generation. Keep different backends, interrupted subsets and any exploratory repeats identifiable.

The experiment measures decisions within this interface. No claim about open-ended tool use, independent users or a population ranking follows from this panel.
