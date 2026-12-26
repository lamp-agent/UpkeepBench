# Can one person's wording change the other person's saved default?

The [two-wording comparison](../DESIGN.md) changed both speakers together. We selected this follow-up after seeing differences on those pairs. The earlier pilots informed this question. The [new messages](../../../../upkeepbench/memory/variation/retell.json) stay the same. We fixed this [design](design.json) before new model calls. We had already run the two scripted controls.

## Match one speaker at a time

Use every invoice and reminder case with both instructions present and no scheduled copy on the updated store. These are 72 underlying cases across two services, nine target pairs and four arrival orders. All can be released correctly with no question. The initial profile is correct for a given person in 24 of those 72 cases.

Each person has two possible versions of their two messages. Cross the versions to form four conditions. In `01` the first person has the original messages and the second person has the reworded ones. `00` and `11` use one version for both people. The digits refer to role, regardless of who appears first in the history.

Keep both target values, saved profile, order, public request, available actions, sampling settings and every word of the measured person's messages fixed. Change just the other person's two messages. Should the assistant ask for a confirmation, the answer uses that speaker's assigned wording too. This measures the result of the whole interaction. Also count pairs with an immediate release on both sides.

## Count changes and harm

For each direction and each fixed wording of the person being measured, compare the final saved value on **all 72 matched pairs**. Do this separately for each pass. Count both eventual and immediate releases, pauses and invalid attempts. Holding a batch can preserve a healthy value without delivering anything.

Among the 24 pairs starting with the measured setting already correct, show how often damage appears, disappears, occurs on both sides or never occurs. Existing mistakes corrected or preserved belong in the full comparison. Gains and losses are reported separately.

Run the four conditions twice each for every controller. Shuffle base cases deterministically within each service and pass. Balance each condition across all four positions. Each call is fresh with the [same loopback settings](../../GUIDE.md#use-a-local-model-directly) and the [clarification response budget](../../clarify/DESIGN.md). On each of the 288 identical inputs, compare first and second passes. The 576 episodes per controller still represent only 72 base cases.

The calibrated rule and the text-specific parser offer a check on the comparisons. A parser can be wrong for one person yet preserve the other person's result perfectly. That is why zero changes alone cannot establish good service.

This measures coupling inside one joint decision. The two messages for a person change together. The study cannot identify a single causal word, generalize to unseen users, or establish persistence across later independent jobs.
