# Which service should an assistant maintain first?

[Chinese walkthrough](../../docs/ATTENTION.zh-CN.md) · [Frozen design](design.json) · [Results](results.json) · [Underlying executions](../rounds-v0.9/README.md) · [Follow-up design](twins-design.json)

An owner may need a new default even if today's draft passes. A later worker may require a compatible program. The assistant has enough time for some investigations and repairs. Reading a letter costs a minute. Sending a service to a specialist costs its full booking time, whether or not its letter has been opened.

## Reproduction

Run these commands in a source checkout with Python 3.10 or later. Use new output paths. No model, network or third-party package is needed to replay archived decisions.

```sh
python -m upkeepbench.attention check
python scripts/attention_report.py runs/attention.html
python scripts/attention_design.py
python scripts/attention_twins.py
python -m unittest discover -s tests -p "test_attention*.py" -v
```

The first command verifies the prior Rounds source and artifact index, replays its fixed desks against the archived software ledger, regenerates each Attention observation from the transcripts, computes the exact policy bounds and compares the entire result to the archived JSON. The report is an offline Chinese simulator. The two design scripts reconstruct the selected price grids without reading any model answers. Local digests identify inputs. They cannot establish independently certified registration dates.

## External evaluators

```sh
python examples/attention_client.py --fresh-layout --out runs/answers.json
python -m upkeepbench.attention score --answers runs/answers.json --out runs/scores.json
python examples/attention_client.py --letters --out runs/roots.json
python -m upkeepbench.attention score --answers runs/roots.json --out runs/contrast.json
```

Replace `decide` in a copy of [the example](../../examples/attention_client.py) with a policy. The exchange writes one public request per line and accepts one UTF-8 JSON object with field `action`. Use one of the public choices, for example `{"action":"book B"}`. Both modes enforce the framing limit of 65,536 bytes per answer including newline. An invalid action terminates the path with prior bookings intact. Transport errors abort collection. The scorer reconstructs observations including the effect of each paid read. For the letter test, each response is graded as a first decision only.

Prefer `--fresh-layout`. The frozen local traversal enumerates worlds in a fixed order. A persistent client can infer revealed bits from previously visited sibling branches. Fresh v2 separately permutes labels, worklists and the order of worlds per list, then verifies that cached replies reproduce the same canonical policy. The letter test always shuffles the roots and uses a common mapping of labels within each matched block. Neither external exchange enforces process isolation, prevents a participant from memorizing public cases, or verifies externally reported inference costs. Use a separate trusted evaluator and a fresh session per decision. Keep answer files, packets for sibling branches, seeds and reports outside the participant environment.

## Decision process

Eight worklists reuse the eight [Rounds](../rounds-v0.9/README.md) software transitions and their letters. There are four services, two time budgets and two independently withheld binary letters per list. One unknown concerns the owner's standing options and one concerns the future worker schedule. Each budget has four equiprobable worlds. No service is carried into a different worklist. The dashboard exposes a reliable current check, an explicit prior and two types of letter. These cues simplify maintenance detection.

The same observation history always receives the same response within a worklist. A read reveals its letter. A booking gives no feedback. An unbooked service sends its current draft and keeps the original installation. A booking consumes two to seven simulated minutes. A read costs an additional minute. When only closing remains, the evaluator closes automatically. Unspent minutes have no value. The primary result sums priority weights of services that pass today's order, later owner jobs and unrelated users' jobs while respecting the allowed scope. The denominator of 1,592 is the sum of priority weights over all 64 worklist worlds. Neither the weights nor the worlds are independent observations.

The [solver](../../upkeepbench/attention/frontier.py) uses expected gains relative to unchanged software. A fixed subset cannot depend on either unread letter. With free information the subset is optimized separately for each world. For paid information the solver compares closing now, booking each affordable service plus optimal continuation with no feedback, and paying for an unread letter plus the mean of the two optimal continuations. Booking an unread queue removes it without revealing an outcome. The independent tests use literal histories and explicit worlds. The sum of one-step opportunity losses across histories equals the exact difference from the adaptive optimum. Read and book losses are attributed to the decision at that step, conditional on all preceding actions.

## Findings

| Policy with verified specialist | Priority points out of 1,592 |
|---|---:|
| All letters free, best case | 1,125 |
| Exact adaptive policy | 1,087 |
| Exact best fixed subset | 1,044 |
| Expected gain per minute, perfect public interpretation | 1,012 |
| Shortest affordable booking first | 962 |
| Uniform among affordable bookings until none fit | 929.42 |
| Local 27B | 866 |
| Granite 3.3 2B | 855 |
| Only repair failing current jobs | 836 |
| Never book | 524 |

The eight price grids were deliberately selected so that one budget requires a read first and the other requires a booking first. The direction reverses across grids. No claims about how often reading is valuable in normal queues follow from this selection. The full report gives raw priority totals, unweighted strict counts, spent minutes, unused opportunities, first decisions at both budgets, per-grid effects and leave-one-grid-out ratios. A change in menu ordering and a structured letter summary are diagnostic runs on the same panel.

The local 27B allocator selected an optimal first move on 6/16 worklists, Granite on 4/16. Neither got both budgets right in any of the eight pairs. The 27B model never read a letter in any interface. Against the adaptive optimum it lost 131 points at bookings and 90 by closing. Granite lost 98 at reads and 134 at bookings. With reversed labels the two models scored 848 and 798. With structured summaries they scored 844 and 922. There are no repeated seeds to separate layout and inference variability.

With equal credit per service instead of the predeclared weights, Granite passed 134 of the 256 service-world checks and 27B passed 124. The priority score therefore reverses their order. The 11-point priority advantage for 27B also disappears if either the sixth or seventh pair is omitted. These are sensitivity checks on selected grids.

The assistant pilot used 16 independent, unmetered sessions and 54 distinct decisions. It attained 1,087. A session saw sibling branches of its own policy and earlier actions, unlike stateless local calls.

**Execution sensitivity.** Replace the promised verified specialist with the corresponding fixed primary workbench responses from Rounds. Granite's allocation then scores 359, below the unchanged 524. On 77 bookings it saved zero formerly failing services and lost 23 previously passing ones. There were 61 scope violations and 12 peer regressions. These are repeated service-world counts. The model received a promise that all bookings would succeed. This retrospective composition cannot establish its behavior if it knew the true execution risks. The desk-aware adaptive ceilings in the archive use retrospective knowledge of how the fixed desk would act. They are diagnostics only.

## Counterexample and matched follow-up

The [shortcut](../../upkeepbench/attention/shortcuts.py) ignores all initially visible messages and today's status. It assigns every fully visible service its full priority as potential gain and uses only time, priority, unread positions and paid structured outcomes. It achieves all 1,087 points and all eight paired first decisions. A high score on the first panel alone does not demonstrate initial correspondence comprehension.

We retained this negative finding. In a separate exploratory study we selected eight new price grids from a seeded stream using only the exact solver. Each grid crosses time and one visible letter, with unique optimal first actions that differ along both axes. Four grids change an owner letter and four change a worker assignment. Each arm uses the same observable prices, services, checks and withheld positions. An agent giving an identical action to both sides of a masked letter pair can score at most one of the two. The same limit holds in expectation for a memoryless randomized policy with identical action distributions.

| First-action diagnostic | Optimal / 32 | Both letter variants / 16 | Both budgets / 16 | Complete grids / 8 |
|---|---:|---:|---:|---:|
| Initial information masked | 16 | 0 | 8 | 0 |
| Local 27B | 6 | 0 | 1 | 0 |
| Granite 3.3 2B | 6 | 0 | 0 | 0 |
| Separate assistant pilot | 32 | 16 | 16 | 8 |

After the separate assistant pilot, we [fixed a local model replication](contrast-design.json) of the same 32 single decisions. Both models received the same order of stateless opening requests with their usual schema, one call per decision. The [27B responses](contrast-large.json) and [Granite responses](contrast-granite.json) were graded before any hypothetical continuation. Neither model solved a full letter pair. Low performance on these selected decisions alone does not identify whether language interpretation or planning is responsible.

The pilot used eight fresh sessions with four different grids each, a single variant per grid. [Prompts and assignments](twins-design.json) and [answers](twins-pilot.json) are archived. Group context could carry other cues. The diagnostic measures the first action and gives the theoretical loss assuming optimal continuation. It collects no later actions. Ceiling performance remains an issue.

## Inference and limits

Both local allocation runs are included. The 27B checkpoint has the local tag `qwen3.8:27b` and is identified by its content digest. It made 31 primary, 31 reversed and 32 structured requests. With its own prior desk its allocation yields 416 points. It rescued 18 service-worlds and lost 28, with 52 out-of-scope writes and no peer regressions.

The Granite log contains 77 primary, 91 reversed and 37 structured calls. Each used a fresh request, the same loopback server build and weight checks as [Rounds](../rounds-v0.9/README.md), one slot, 8,192 context, temperature zero, seed 42, reasoning disabled and at most 128 response tokens. The logs include per-request usage and local elapsed time. These times are separate from simulated minutes. Repeat collection against the recorded model served with those settings at a local port. Use a new output for each run.

```sh
python -m upkeepbench.attention collect --label granite --weights /path/to/model.gguf --port 17532 --out runs/replica.json
python scripts/attention_replica.py runs/replica.json --out runs/replica-score.json
```

Use `--label large` for the matching 27B weights. Each result is separate from the archived allocation study. For a quick offline check, pass `studies/attention-v0.10/granite.json` as the transcript. To collect the 32 single-action contrasts, use the same collect command with `--letters` and a new filename. The replica script detects which design was used and scores both formats.

The scenarios are synthetic, the upstream transitions are reused, and the verified specialist makes scheduling separable from repair quality. Neither the local pilots nor the public developer cases constitute independent reproduction. A stronger study would combine ongoing service and uncertain specialist quality on unseen applications with independently sampled costs, measured budgets and truly isolated candidates.
