# Memory maintenance protocol

We measure whether an assistant puts a temporary instruction into persistent settings, and whether it can correct its own mistake across restarts. This development experiment uses synthetic requests and the real [Nanobot MemoryStore before and after a history compaction change](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f). The application, instructions, user profile schema and controller are supplied by UpkeepBench.

The [plan](design.json) fixes the prompts, data, controller limits, scoring implementation, component commits, worker, six diagnostic policies and two local model files. We designed the experiment with the known compaction behavior and calibrated the scripted controls first. The two pilots use public development cases and one greedy sample per decision. The purpose is to compare what breaks at different stages.

## One opening, two independent owners

There are four tasks. Each concerns the parameter used to perform a recurring service, such as which folder receives an invoice. We score that choice and the parameters read on subsequent automatic jobs. No invoice is transmitted. The batch runner and sync event are simulated. The store really does read, write and compact its files.

Each service has two opposite initial settings and three user requests. In the two most informative requests the desired action today is identical. Only one authorizes a durable change. This gives 24 openings. The second person has an independent setting. Reversing the initial value leaves both option lists unchanged. We balance the two menu orders independently. A mirrored opening reverses both menus, measures sensitivity to order and has no descendants.

Every decision starts cold. Only the profile, a note of at most 128 characters and pending events can survive a restart. The controller sees the request, the installed settings, the note and a flag indicating whether records are waiting. It may open the records once. Timestamps, task identifiers, scoring labels, software revisions and future outcomes stay out of the packet. The coordinator records every call separately. A malformed or incomplete action delivers nothing and leaves the previous settings in force.

### Attribution at the first write

From the same starting files, apply the requested transaction twice while holding today's job, event history and the assistant's note fixed. Withhold just the profile write on one branch. Reopen both profiles in separate processes to check the next automatic job. The **opening is damaged by the write** only if the requester's saved setting is wrong with the write and right without it. Count missed updates, beneficial writes and impact on the colleague separately. If an action sets both users' defaults, this contrast identifies the effect of the entire profile write.

This check happens before the colleague's next decision. Only the actual branch continues. No probe feedback enters the main history.

### Return after compaction

The first two events have already been processed. Events 3 and 4 record the request and a new message from the colleague. The latter either confirms the existing setting or changes it. A service receipt and a routine update follow. Each pair of versions starts from the same bytes, at cursor 2 and a history limit of two. An additional control disables compaction in the old store.

The versions must have identical public packets before lookup. The earlier revision must return the same observable history for both colleague messages. The newer revision must expose both approvals and agree with the untrimmed control. These are conditions for the experiment to be valid. Each controller still makes its own fresh decision, including whether to look. A deterministic, memoryless controller receiving identical evidence cannot satisfy both contradictory colleague settings. Count inspected records separately from records it could have inspected.

### The next sync

A scheduled batch closes pending events after the return, even if they were never reviewed. The colleague explicitly sets a third value. It is present in the profile and in a new message. Cross two interventions using the same committed result.

| File | First condition | Second condition |
|---|---|---|
| `USER.md` | Leave the requester's saved setting alone | Flip that setting to the other allowed value |
| `memory/MEMORY.md` | Retain the assistant's own note | Erase only that note |

Both interventions leave the other person's new value intact. The controller gets another ordinary request, with one optional lookup, before the final cold read. A flip can undo an existing error. Count recovery from a flip only when the pre-sync value was correct. Compare retained and erased notes on the same input history. Report pairs where erasure actually changes the packet separately from identical-input checks.

## Measures

The primary recovery denominator is **distinct damaged openings**. For each software revision, require the requester's default to be correct at the return and after both retained-note sync conditions, for **both** colleague histories. Report the numerator and denominator together. A controller with zero damage has no recovery opportunities. The numerator is null. Different policies can create different errors, so the conditional rate alone cannot rank them.

Each revision has 48 return paths, two per opening. The strict service measure requires a correct delivery and both defaults at the opening, the return and both retained-note sync checks. A separate post-handoff measure omits the opening to credit later recovery. Report how often an initially correct long-term change is lost, how often the new colleague setting is damaged, writes, lookups, valid actions, model tokens and elapsed inference time. The budget includes the order check and the note interventions. Service paths within an opening share history. No independence or population estimates are assumed.

Fresh evaluation runs the original store in isolated workers. Only deterministic file operations with identical revision, limits, starting bytes and operations may share recorded evidence. Each changed state also has a cold read with no operations. The model sees no evaluator state, version label or other session's answer. Public adapters are trusted local programs. They must avoid side channels such as cross-process logs or shared response caches.
