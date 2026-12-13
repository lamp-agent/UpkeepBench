# Related work and scope

Literature review through 13 December 2026. This is a focused comparison of
public research reports. Some are recent preprints. We make no priority claim.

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

UpkeepBench is a **structured synthetic development harness**. Consider a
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
