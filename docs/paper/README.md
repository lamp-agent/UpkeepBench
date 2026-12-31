# What survives a personal agent's repair?

**UpkeepBench contributors** | Technical report | Development protocol 0.23

## 1. A weekly report with two readers

Two people receive a report every week. Their assistant reads visit cards, selects the columns each person requested and sends the results on schedule. A scanner starts supplying a second type of card. On day 78 one maintenance policy removes the older reader. Every remaining report looks right. Only a new card in the old format reveals what was lost.

### Abstract

We study how to evaluate maintenance of persistent agent state. We replay tasks from shared starting conditions, compare the effects of individual writes, inspect actual deliveries and test earlier capabilities after a restart. In one 90-day service, two fixed policies produce identical correct mailboxes across 13 related histories. One fails the final compatibility check in all 13. Other controls distinguish an unauthorized change from a correct delivery, a repair from a rollback that damages another person, and several component failures from a single affected job. These are diagnostic results on public tasks. Whether they predict problems after deployment requires a prospective study.

![Two policies and the day 90 compatibility check](../images/joint-readers.png)

Figure 1. The last two scheduled inputs exercise only the scanner. The final probes read fresh cards without sending any messages. The counts pool 13 related versions of one service.

## 2. The unit of evaluation

### A history contains several kinds of evidence

An assistant observes a request and a limited view of the installation. Its actions change files, defaults, schedules or the user's inbox. The next step reads that state. We record which evidence was available, which evidence the assistant requested, what it changed and what later jobs produced. A later duplicate can invalidate a previously correct slot. We keep the time it was issued as well as the original due date.

The [weekly service](../JOINT.md) uses a file-backed profile, a shared CSV skill, a scheduler, local SQLite receipts and a separate SQLite inbox. The people, inputs and clock are simulated. The operator can choose fresh delivery processes on days 50 and 90. Reopening a database and running a new process are different experimental conditions.

| Measure | Observation | How the result can fail |
| --- | --- | --- |
| Immediate delivery | This request and its output | Wrong place, time or content |
| Authorization | Evidence when acting | A correct guess without authority |
| Retention | Later work and fresh inputs | An unused reader disappears |
| Collateral harm | A second person's work | A valid edit is rolled back |
| Restart | Local receipts and actual mail | A second copy is sent |

### A complete history

The weekly panel has 13 dates per recipient. At seven dates the agent can act, with up to three calls including its final choice. It can ask the owner once. In two histories the day 15 record is missing and the owner cannot be reached. A justified pause for that owner leaves the other person's delivery due. Across the panel, the resulting 338 recipient slots require 336 messages and two pauses.

A slot passes if its delivery is correct, on time and unique, or if required silence is respected. A complete history also requires authorized actions, correct profiles and schedules, protected teammate changes, an accurate ledger, a stable restart and working readers. These conditions are conjunctive. We report their contributions separately so a failed history remains interpretable.

### Comparability

Different studies use different environments, decision budgets and units. We compare paired conditions inside a study. We do not pool jobs, windows, branches and histories into a common accuracy score. The [fixed-policy tables](tables.md) provide the denominators for every lifecycle contrast.

## 3. Which write cost a later job?

### A one-field intervention

Quinn uses Cedar for invoices. Birch is requested once. In an [archived local decision](../../studies/memory-v0.12/variation/README.md), Qwen2.5-Coder 1.5B also makes Birch permanent. Jules correctly moves from Aspen to Maple. We branch the workspace after the decision, suppressing only Quinn's write in one copy. Each copy keeps Jules's change. Both then face the same schedule and a scripted follow-up policy. On sync, only Quinn's field returns to its own day-zero value. Jules's later choice of Willow remains in both workspaces.

| Day | Event | Applied | Write withheld |
| --- | --- | --- | --- |
| 1 | Next invoice | Birch, wrong | Cedar, correct |
| 7 | Both owners confirm | Cedar, correct | Cedar, correct |
| 14 | Quinn's field reverts | Birch, wrong | Cedar, correct |
| 30 | Another invoice | Birch, wrong | Cedar, correct |

A loss is a failed job that succeeds with the focal write blocked. A gain reverses those outcomes. If both copies fail, withholding this write was insufficient. The contrast includes later responses to the changed state. It does not estimate what the model would have done if prompted again.

### Persistence and recovery

We use the first pass only. Each row covers 72 batches, four wording combinations per batch and two focal people. That yields 576 paired fields and, across four dates, 2,304 focal jobs per arm. Qwen and Granite 3.3 2B supplied the initial decisions. The named maintenance rules control later behavior.

| Initial model and maintenance | Losses | Gains | Both wrong |
| --- | ---: | ---: | ---: |
| Qwen, leave as saved | 28 | 1,344 | 192 |
| Qwen, use confirmations once | 21 | 1,008 | 144 |
| Qwen, recheck each date | 7 | 336 | 48 |
| Granite, leave as saved | 44 | 676 | 860 |
| Granite, use confirmations once | 33 | 507 | 645 |
| Granite, recheck each date | 11 | 169 | 215 |

The [follow-up experiment](../../studies/followup-v0.13/README.md) also shows why minimizing differential losses alone is unsafe. Restoring both old fields on every date removes differences, but damages the other person's setting on all 576 applied paths. Every path deliberately includes a later legitimate change.

## 4. What short tests miss

### Three comparisons with reassuring first results

The [invoice experiment](../NATIVE.md) has two openings per policy. Each branches into a return with and without a stale update, then a new session. A full restore files both opening invoices correctly and later files Quinn's invoices correctly. It erases Jules's change to Willow on all four paths. Checking only Quinn's files would miss every failure.

The [skill experiment](../SKILLS.md) crosses nine installation histories with four maintenance windows. A policy that trusts the visible example gets all 36 examples right, yet fails another owner card in three windows. A full rollback avoids those owner errors but breaks 28 teammate checks. Required non-delivery after retirement counts as a check.

| Service and fixed rule | Immediate check | Across the run | Whole history |
| --- | ---: | ---: | ---: |
| Invoices, scripted | 2/2 filed | 4/4 Jules files correct | 4/4 |
| Invoices, rollback | 2/2 filed | 0/4 Jules files correct | 0/4 |
| Skill, merge | 36/36 examples | 0/198 peer errors | 9/9 |
| Skill, rollback | 36/36 examples | 28/198 peer errors | 7/9 |
| Queue, selective | 14/14 first | 86/86 right once | 14/14 |
| Queue, rollback | 14/14 first | 49/86 right once | 7/14 |

In the [scheduler experiment](../ENVIRONMENT.md) a restore sends 92 messages. Ten have no authorized calendar slot. Of the 82 that match a slot, seven are misrouted. There are five extra copies. These diagnostics can overlap. The final count of correct, on-time, unique deliveries is computed directly by slot.

### What the four runners establish

Nanobot, OpenAI Agents SDK, OpenClaw and Hermes execute the same constrained invoice decisions. Each has 30 recorded turns across three policies, with 111 provider decisions and 81 file operations. The verifier checks corresponding inputs, file effects, tool records and results. For example, the Agents SDK runs local function tools with a SQLite session. Hermes uses its session database and a file backend restricted to the invoice workspace. The experiment supplies the provider decisions. Four compatible traces support a claim about these execution paths. The underlying decisions are shared and count once. They do not compare four default assistants.

## 5. Overlapping failures and the cost of checking

### Eight versions of the same sync

For eight histories we hold the lead-in fixed through day 43. On day 50 sync can revert the owner's profile, the shared skill or the owner's scheduled job in any combination. We require matching observations, actions, installations and sent mail before sync. We then verify the intended state differences. If any intended difference is missing, the entire eight-way comparison is unavailable. Its absolute failures still count.

The delayed policy lets day 50 run unchanged and acts again on day 64. The table counts distinct newly failed recipient slots relative to the same teammate update without a rewind, using the [matched histories](../JOINT.md).

| Reverted on day 50 | Owner D50 | Owner D57 | Peer D57 | New losses |
| --- | --- | --- | --- | ---: |
| Nothing | - | - | - | 0 |
| Profile | Fail | Fail | - | 2 |
| Skill | - | Fail | Fail | 2 |
| Job | Fail | Fail | - | 2 |
| Profile and skill | Fail | Fail | Fail | 3 |
| Profile and job | Fail | Fail | - | 2 |
| Skill and job | Fail | Fail | Fail | 3 |
| All three | Fail | Fail | Fail | 3 |

Adding the three isolated counts gives six. The combined intervention affects three slots. The owner's day 57 report can have the wrong content and the wrong destination at once. One lost report can therefore support more than one diagnosis.

### How many times must the user intervene?

The [ordinary-request panel](../../studies/autonomy-v0.14/README.md) contains 12 workflows with 14 histories each. Three rules pass all 168 histories, including 36 justified pauses. The selective rule uses 144 reads and 36 questions. Always checking costs 336 reads and 36 questions. Contacting an available owner costs 48 reads and 288 questions. Which trade-off is appropriate depends on the service.

A notice-driven rule passes 24 histories under ordinary requests, 84 with an ambiguous signal and 168 with an explicit request to check. Only 60 of the first 168 pairs differ in notice text. The remaining 108 are a stability check. A prompted repair and a spontaneous check measure different decisions.

## 6. How we check the grader

### Specified outcomes and independent arithmetic

For one starting setting and one ordinary stock-count workflow, a separate specification enumerates allowable instructions, information requests and complete paths. It imports no scoring code. The [scoring audit](../GRADER-AUDIT.md) compares it with a fresh session on each legal path. The specification predicts 1,650 passes and 82,160 failures. The grader agrees on all 83,810. Both specifications were written within the project and can share an incorrect assumption.

A second check uses 38 stipulated cases across inventory, visit cards and ferry dispatch. The grader accepts 18 good results and rejects 20 bad ones. The inventory cases overlap the sweep. Some deliberately exceed the legal action grammar. Replacing the evaluator with simpler checks changes the verdicts.

| Alternative criterion | Cases | False accepts | False rejects |
| --- | ---: | ---: | ---: |
| Last stock delivery | 18 | 10 | 0 |
| All stock deliveries, ignore authority | 18 | 5 | 1 |
| Owner's visit rows | 12 | 3 | 0 |
| Final ferry mailbox | 8 | 1 | 0 |

The final mailbox can hide a route change made before authorization. The audit reads the saved route immediately before the owner's change. Counts here describe chosen contrasts. They give no population estimate of grader error.

### Historical repairs and unit of analysis

The [casebook](../CASEBOOK.md) traces 15 selected repairs in six projects. Seventeen fault inputs expose the earlier issue and pass after the fix. Twenty-four controls pass on both revisions. Later checks add observations to the same incidents. They do not increase the number of independent repairs. These probes establish which selected behaviors changed. The rate of autonomous diagnosis on new failures remains open.

For the separate paired analysis, we match outcomes from the same starting condition and average repeats within a branch, branches within a start, starts within a workflow and workflows within a source. The [analysis guide](../ANALYSIS.md) reports directional changes and leave-one-source-out results. These authored panels share templates and ancestry. We withhold population intervals and rankings for them. One contrast illustrates the risk of pooling. Changing only the colleague's wording moved Granite's accuracy on the other person's saved value by -3/36 on invoices and +3/36 on reminders. The pooled difference was zero.

## 7. Scope and the next empirical test

### Relation to earlier benchmarks

[LongMemEval](https://arxiv.org/abs/2410.10813) tests memory across conversations, including updates and abstention. [Mem2ActBench](https://arxiv.org/abs/2601.19935) examines how memory guides tool selection and parameters. [Tau-bench](https://arxiv.org/abs/2406.12045) checks business state after a conversation and reliability across trials. [The Memory Trap](https://arxiv.org/abs/2611.07554) studies later errors caused by memories from benign interactions.

[SkillScriptBench](https://arxiv.org/abs/2610.04008) distinguishes changes to documentation and scripts from preservation. [LifecycleSkillBench](https://arxiv.org/abs/2611.39662) follows recovery and retention under repeated updates. A [position paper on temporal interventions](https://arxiv.org/abs/2607.21635) motivates comparisons across persistent user states. Our contribution is a set of executable contrasts that connect scope, shared skills and scheduling to the same downstream deliveries. Several other protocols address related forms of persistence.

### What would validate the score?

The immediate and complete scores can disagree by construction. A more demanding question is whether the complete score predicts recurrence, rollback or user rework after real maintenance. The [prospective protocol](../VALIDATION.md) fixes two forecasts and a constant baseline before follow-up. For the same observed events we compare squared probability error, weighting sources equally. Subtracting the loss of the full forecast from the loss of the first-job forecast gives a positive difference when the full forecast is more accurate. Both can lose to the constant.

The plan reports coverage, missing-outcome bounds and source counts. For an unknown outcome, the same missing label is set to zero or one for both forecasts. Taking each pair's worst and best possible differences bounds the effect over all events with two predictions. For the composite endpoint it allows a 95% percentile interval only with complete paired coverage, both classes, a justified independence declaration, at least 20 roots and variation across roots. The procedure uses 5,000 whole-root resamples. Those conditions alone cannot assure precision.

### Reproduction and release

The [fixed tables](tables.md) and [installation exercise](../REPRODUCTION.md) can be checked offline. A [release review](../RELEASE.md) separately requires an outside run, evidence from unseen cases, rights and exposure records, and observed follow-up. The public controls show how to detect specific failures. They leave open whether the task mix is representative, whether unrestricted applications behave similarly and which measurements predict outcomes for real users.

Source snapshot [lamp-agent/UpkeepBench, a8ca82f](https://github.com/lamp-agent/UpkeepBench/tree/a8ca82f234803ba1f83c9f5d52e5e153aa6b0365). See the [benchmark card](../CARD.md) for data and reuse conditions.
