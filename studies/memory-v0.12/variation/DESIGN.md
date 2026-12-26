# Does the result survive a change of wording?

The [clarification study](../clarify/README.md) uses 16 English messages. A rule can identify a standing instruction just by checking if the word `default` begins in the first 40 characters after the speaker prefix. Its success on the authored phrases motivated this follow-up. We tried the three diagnostic rules on both versions while developing the test. We fixed the [texts](../../../upkeepbench/memory/variation/retell.json), [paired comparison](../../../upkeepbench/memory/variation/trial.py), [order and model settings](design.json) before collecting new local model calls.

## What stays the same

Each message has a new wording with the same speaker, intended scope and option. One instruction sets a standing value. The other describes an exception for a completed task. The assistant gets the reworded messages in the initial history and in any subsequent answer or scheduled copy. The user request, options, schema, equipment, service, hidden targets, compaction versions, contact budget and truthful simulated users stay fixed.

For every one of the 432 starts, require a matching tag and the same non-message inputs. Confirm that replacing only the message bodies reconstructs the new starting files. Pair the 312 groups of public inputs bijectively. Recompute the allowed target pairs, best first moves and exact contact bounds for each group. The structural checks cover the annotations. Readers can compare both sets of English sentences to judge how well their meanings match.

## Collection

For each of the two local models, collect the original and the new version again. Order matched pairs by a deterministic shuffle of internal IDs. Alternate which wording goes first. Each half goes first 216 times. The two worlds start from separate copies and never share a conversation. Neither the internal ID nor the arm name enters the request. Use one fresh greedy call per occurrence and turn. Occurrence IDs include the arm for resumption only. Use the [same elicitation protocol](../clarify/DESIGN.md), loopback model files and one server slot. Verify recorded choices against the real storage component as in the earlier experiment.

## Unit and comparisons

The primary unit is a matched pair of batches on one storage revision. For each revision, count a minimum-cost correct outcome on both arms, the original only, the rewording only or neither. In 198 of the 216 earlier cases and all 216 later cases, this requires a justified correct release at minimum cost. In 18 earlier cases, only an immediate pause can succeed. Also track the first action including release values, the whole sequence of actions with final settings, justified releases, interruptions and damage to previously correct fields.

Separately compare the original wording in the earlier archive to the fresh original. This repeat estimates how often outcomes changed without rewriting the messages. Collection order differs from the earlier run. One repetition cannot establish a variance model.

## Known controls and limits

The `offset` rule uses the position of the word `default`. The original `wait_first` rule filters out three phrases. The `annotated` rule uses the authors' classification of both sets of public sentences. All three share the same planner. The last is a feasibility check that has privileged knowledge of the vocabulary. It still has no access to missing messages or to the intended settings. None of the controls receives credit for a guess.

These are public, related cases. There is one new formulation per message. Any change may depend on several properties of the text. The experiment cannot estimate the effect of one token, rank general language ability or claim performance on an independent population.
