# UpkeepBench benchmark card

[UpkeepBench](../README.md) · [中文](CARD.zh-CN.md) · [Research report](paper/README.md) · [Source inventory](CASEBOOK.md) · [Release checks](RELEASE.md)

## Intended use

Use the public development tasks to diagnose a change to a personal assistant, compare two controllers under the same conditions or test a component migration. The central question is whether today's decision leaves the assistant able to do later work while respecting each person's instructions.

A result names its study, protocol, scenario selection and execution method. A passing case describes that workload. An overall model ranking, a population failure rate and a prediction about a specific user's service would require other data.

## Composition

| Public study | Counting unit | Scope and evidence |
|---|---|---|
| [Memory](../studies/memory-v0.12/README.md) and [follow-up](../studies/followup-v0.13/README.md) | One field in a shared batch | Compare a recorded write with withholding that field. Follow both recipients over four later dates. Reuse of earlier decisions is explicit. |
| [Autonomy](../studies/autonomy-v0.14/README.md) | Service history within a cue | Twelve workflows, fourteen histories each. The same histories receive three levels of notice. The calibration subset has three services. |
| [Invoice execution](NATIVE.md) | Opening and two continuations | Two opening instructions, four paths per policy. Four runtimes execute shared decisions. Runners add implementation evidence. |
| [Skills](SKILLS.md) | Installation history | Nine histories, four maintenance windows and a final unattended date. Inspect examples, fresh cards, teammate output and retirement. |
| [Environment](ENVIRONMENT.md) | Scheduling history | Fourteen histories with 86 authorized slots. Observe local jobs, indexes, delivery receipts and an independent inbox. |
| [Joint](JOINT.md) | Related 90-day history | Thirteen histories of one weekly service. Two recipients share a skill. Seven decision windows, 13 scheduled dates and an extra read-only check. |
| [Historical changes](CASEBOOK.md) | Upstream repair event | Fifteen repairs across six open-source projects. Seventeen fault inputs and 24 controls. Later checks reuse the same sources. |

These panels are linked. For example, the follow-up study branches from earlier memory records, and the weekly service uses components from the memory, skills and environment studies. Counts from the rows cannot be added. The [study index](STUDIES.md) includes additional development panels and older protocols.

## Origin and visibility

The public services use authored inputs, simulated identities, task-specific clocks and known reference outcomes. Some operate on real files and databases. Some replay a trace captured from pinned open-source software. The historical incidents were selected from known fixes. The public source inventory documents overlaps, adapters and gaps in observations. The model interfaces record constrained choices where specified. Access to a real runtime alone does not imply unrestricted autonomous control.

All checked-in tasks, answers and recorded model behavior are exposed development material. The two [intake examples](../examples/contributions/manifest.json) form one public development group. No private test split is distributed. Record previous access to tasks, answers or related training material when reporting a run. Renaming a task, permuting choices or replaying it through another framework does not remove exposure.

## Reporting

- Identify the commit, study digest, controller or weight digest, execution backend, cue, selected histories, tool and token limits, and any retries. Distinguish a fresh model call from a replay, and a reference implementation from an upstream worker.
- Report first deliveries and entire histories alongside invalid actions, unjustified guesses, deferrals, colleague harm, costs and later failures. Keep missing outcomes separate from failures. Specify how cases were selected.
- Use [matched comparisons](ANALYSIS.md). Count a shared opening once. Group variations, continuations and retries by source. The public panels do not justify independent sampling assumptions. Check the [grader audit](GRADER-AUDIT.md) before interpreting exact scores.
- For a new held-out study, identify the originating workflow, contributor and shared causes before assigning cases. Follow the [custody procedure](BLIND.md) and [prospective follow-up plan](VALIDATION.md). Keep real records under the authority of their owners.

## Running and reuse

The local example programs and core replays use Python 3.10 or later. Fresh model inference, fresh upstream execution and generating the PDF have separate requirements. Use only trusted code with the in-process SDK. External clients execute with the operator's privileges. Keep synthetic workspaces separate from personal files and production services. The demos send no email and do not contact a model provider.

Original software, documentation and fixtures are under [Apache-2.0](../LICENSE). Model weights and upstream projects are obtained separately under their own terms. Review generated text, consent and source rights before sharing new material. See [contribution guidance](../CONTRIBUTING.md) and [citation metadata](../CITATION.cff).
