# UpkeepBench milestones and release criteria

[Home](../README.md) · [中文](PLAN.zh-CN.md) · [Benchmark card](CARD.md) · [Technical report](paper/README.md) · [Related work](RELATED_WORK.md)

The current development preview is **0.23.0.dev2**. The numbers below identify development milestones. Use the Git commit and each study's protocol identifier to locate an exact experiment.

## What should a maintenance test establish?

A user asks for one invoice in Birch and wants later invoices in Cedar. The agent can file it correctly while changing the wrong default. A later confirmation might restore Cedar, and a stale sync might undo that repair. Looking at either successful invoice in isolation misses what the agent left behind.

We follow the change through later work. A result needs evidence of what was delivered, which persistent state changed, who authorized the change, whether a teammate was affected and what the repair cost.

| Milestone | Evidence available today | Question it helps answer |
|---|---|---|
| 0.12 | [Memory](../studies/memory-v0.12/README.md) and [historical repairs](../studies/incidents-v0.12/README.md) | Which instructions should survive? What failed in 15 repairs across six projects? |
| 0.13 | [Later orders](../studies/followup-v0.13/README.md) | What changes across four days if a single write is intercepted? |
| 0.14 | [Self-initiated checks](../studies/autonomy-v0.14/README.md) | Will an assistant notice a maintenance need in an ordinary request, after a warning or under explicit instructions? |
| 0.15 | [Four execution frameworks](NATIVE.md) | Do the same invoice decisions produce the same files and preserve a teammate's change after a restart? |
| 0.16 | [Paired model runs](../studies/autonomy-v0.16/README.md) | How sensitive are the twelve services to prompts, repeated inference, menu order and starting values? |
| 0.17 | [Agent interface](SDK.md) and [regression comparison](COMPARE.md) | Which changed decision led to the first new failure? |
| 0.18 | [Shared skills](SKILLS.md) | Can an update support two formats, recover an interrupted install and respect a deliberate retirement? |
| 0.19 | [Work environment](ENVIRONMENT.md) | Do schedules, indexes, mounts and receipts agree with the actual inbox after a restart? |
| 0.20 | [Ninety days of weekly reports](JOINT.md) and [model runs](JOINT-PILOT.md) | Can a single workflow keep its memory, shared skill and scheduler working together, including a format unused in the last two weeks? |
| 0.21 | [Source families](CASEBOOK.md) and [case intake](INTAKE.md) | Which cases share an origin, who has permission to use them, and what has already been seen? |
| 0.22 | [Grader checks](GRADER-AUDIT.md), [paired analysis](ANALYSIS.md) and [follow-up](VALIDATION.md) | Does judgment agree with actual effects? What can be compared, and which predictions must be fixed first? |
| 0.23 | [Offline reproduction](REPRODUCTION.md), [blind evaluation](BLIND.md) and [release checks](RELEASE.md) | Do the source, package and evidence match? What still needs outside review? |

Three local models completed invoices, recurring orders and weekly reports. From a checkout, `python scripts/pilot_inventory.py --require qwen granite large` checks all nine panels. The [cost table](paper/local-models.md#recorded-inference-costs) counts 7,479 recorded replies including paired controls, invalid actions and length limits. Four runtimes share the same invoice decisions. The totals exclude two interrupted [weekly requests](JOINT-PILOT.md) without a reply. Earlier studies are in the [experiment index](STUDIES.md).

## Evidence needed for v1.0

The next research question is whether the complete maintenance result predicts recurrence, rollback and user rework better than performance on the first order. Compare both forecasts with a simple baseline fixed in advance. Retain negative results and uncertainty.

| Stage | Evidence to retain | Who is needed |
|---|---|---|
| 1.0 RC1 | A named candidate commit, a clean installation, the environment, original receipts, differences and sharing permissions. | An operator outside the project who performs the [reproduction](REPRODUCTION.md). |
| 1.0 RC2 | A prior commitment to private cases, exposure history, the first attempt under the agreed budget, separate judgments on the same traces, disagreements and overruns. | An authorized custodian, executor and independent reviewer following the [blind protocol](BLIND.md). |
| 1.0 | Forecasts retained before observation, actual later outcomes, permission and redaction records, missing data analysis and an explicit review decision. | People with permission to observe real events, assess outcomes without seeing predictions, and decide which claims the evidence supports. |

RC1 and RC2 are review stages of the same frozen build. Retain the package version, commit and offline kit before registering the study. Reproduction and follow-up require the exact package version even if the `protocol_id` stays the same. Start prospective follow-up early enough to observe the agreed window once the build is fixed and permission is in place. Reassess comparability if a prompt, task, budget, sample or scoring rule changes. The [release command](RELEASE.md) can identify missing materials and prepare an index for review. Authority to publish remains with the responsible people.

## What to add next

Prioritize authorized incidents from distinct sources. Add a workflow when it distinguishes a failure the current tests cannot observe. Keep healthy controls, justified waiting, irreversible effects and failures that recur after a repair. Accept different successful repairs by checking the resulting state and later behavior.

Report effort, interruptions and uncertainty alongside success. Varying prompts and replaying decisions can measure sensitivity or execution consistency. These variations share source histories. A public ranking would need comparable scope, budgets, sampling units and exposure controls agreed before collection.
