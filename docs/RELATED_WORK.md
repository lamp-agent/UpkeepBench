# Related work and scope

Updated 26 December 2026. This is a focused comparison of public research
reports, including recent preprints.

## Memory maintenance in a personal assistant

Several evaluations ask whether personal memory changes what an assistant
does. [Mem2ActBench](https://arxiv.org/abs/2601.19935) examines the tool
parameters it selects. [VitaBench 2.0](https://arxiv.org/abs/2605.27141)
also asks how agents obtain missing information. In
[MemPABench](https://arxiv.org/abs/2610.30485), users have preferences
about clarification, confirmation and independent action. These tasks
make the cost of asking again visible.

[The Memory Trap](https://arxiv.org/abs/2611.07554) follows mistakes
across benign interactions. Scope can be lost while writing a memory
or when applying it to another task. [Safe Personal RSI](https://arxiv.org/abs/2611.23651)
compares reusable prompt changes with the current instructions and uses
temporary reversals to guide repairs, holding model and runtime fixed.

Our [memory experiment](../studies/memory-v0.12/README.md) asks three
questions that can give different answers on one trace.

1. Would the next automatic job still have been correct if the profile
   write had been withheld while the same handoff note was saved?
2. After history compaction, can two opposite instructions still be
   distinguished by reading everything the assistant may access?
3. Does recovery preserve the other person's later, independent edit?

Only the first is an intervention on the original write. The second
uses two versions of one storage component. The third checks service
after a controlled sync. The handoff and automatic jobs are simulated.
The number of distinct damaged openings can differ across controllers.
Models that avoid damage have no opportunity to demonstrate this kind
of recovery.

## What existing evaluations establish

[Repo2Skill-Evo](https://arxiv.org/abs/2608.21964) studies how repository
instructions age across releases. Agents receive the earlier skill set and
the official release patch. They must revise obsolete instructions while
retaining guidance that still applies.

[LifeTrail](https://arxiv.org/abs/2612.09085) uses multimodal life records
to ask questions about memory, personalization and proactive assistance.
See the [Chinese comparison](LANDSCAPE.zh-CN.md) for adjacent areas and
testable limitations of the present study.

[LifecycleSkillBench](https://arxiv.org/abs/2611.39662) is a particularly
close comparison. It pairs reproducible changes with affected and protected
tasks, then follows recovery, retention and error propagation across updates.
Its companion method, CoordinateClosure, considers facts, interfaces,
execution boundaries and policies. This work already establishes the value
of testing working behavior after a repair.

[AgingBench](https://arxiv.org/abs/2605.26302) follows agents across sessions
and distinguishes degradation caused by compression, interference, revision
and maintenance events such as a model swap. Its counterfactual probes help
locate failures in memory writing, retrieval and use. A wrong answer alone
provides weak evidence about which component needs attention.

[SkillScriptBench](https://arxiv.org/abs/2610.04008) tests repair of
executable skill packages. Its controlled comparisons present the same
request with clean packages, faulty documentation, faulty scripts or both
faults together. These controls expose unnecessary edits and damage to
working capabilities.

[ReScopeBench](https://arxiv.org/abs/2611.05450) introduces silent changes
within streams of interactive tasks. It tracks structural knowledge and
reusable rules alongside task performance. An agent can record the right
update and still fail to apply it.

[Toward User-Conditioned Evaluation of Personal LLM Agents under Temporal
Interventions](https://arxiv.org/abs/2607.21635) proposes replaying a change
against different users' accumulated states and tracing effects across
components. The authors explicitly limit their gap analysis to the protocols
they audited.

## What this prototype tests

UpkeepBench combines [replays of published component changes](../studies/incidents-v0.12/README.md)
with controlled development tasks. Consider a
PDF filed in the wrong folder. The scanner could have selected the wrong
metadata field, the remembered project mapping could be stale, or a volume
could point to the wrong folder. A one-time transfer override could produce
the same symptom with all persistent settings intact.

The original track provides bounded settings. Lab also accepts edits to
Python scripts. Recovery gives the agent two snapshots and paired schedules
that differ in a decision about an upcoming change. The harness runs the workflow on the original input,
new inputs and cases that should keep working. Can the agent use the
available evidence to choose a durable correction from ambiguous symptoms
without breaking unrelated behavior?

Field follows the same installation from a real Python edit through an
owner's decision and a remount. Merge adds a staged update for another
user. Its matched pairs start from byte-identical files with different
authorization decisions. See the [source cards and limitations](FIELD.md).

[Upgrade](UPGRADE.md) tests the same installed program against two actual
library versions. An owner can also change the settings independently of
the library upgrade. The four transitions are deliberately selected examples.

[Watch](WATCH.md) adds real feedback from the assistant's proposed repair,
a paired consent decision and a later remount to eight package transitions.
The note ablation replays an identical snapshot with the note hidden. Clean
histories ensure that early file changes cannot reveal an owner's decision.
Each workflow has four correlated paths. All note comparisons are descriptive.

[Continuity](../studies/continuity-v0.7/README.md) holds the cold start
constant across a pair of earlier decisions and evaluates two services
separated by a queued sync. The actions choose pre-existing revisions.
The structured receipt policy reaches the ceiling, which limits inference
about free-form diagnosis or general agent competence.

Performance over months of use, on unseen software changes and with evolving
personal histories still requires independent longitudinal evaluation.
