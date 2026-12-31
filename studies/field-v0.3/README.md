# Field and Merge pilot · 13 December 2026

This directory contains **development answers**. Keep it separate from solver observations. No real accounts, notebooks, trip histories or production service changes were used.

## Reproduction

The current editor rejects overlapping matches. For example, `aba` occurs twice in `ababa`. The original editor counted one occurrence. [The replay script](../../scripts/reproduce_field.py) checks the exact change against the original engine digest and rejects any archived search string with a nonempty proper prefix equal to its suffix. None of the 9 Field or 15 Merge search strings can overlap themselves. Both match rules therefore agree on these actions for any file contents. The counterfactuals add only restores, writes or empty action lists. The original design, observations and results remain fixed.

Run from the repository root. The [Field guide](../../docs/FIELD.md) describes the pinned Docker image, trusted adapter boundary and hosted execution limits. Each command below expects a new output path.

```sh
python scripts/reproduce_field.py --out runs/replay-field --full --workers 4
python scripts/field_report.py --source runs/replay-field --out runs/field-study.html
python scripts/reproduce_field.py --out runs/review-field --full --from-reports runs/replay-field
```

The first command executes four Field and three Merge conditions, reconstructing all candidate states from the recorded development decisions. Omitting `--full` limits the run to the original Field pilot. The second command builds the interactive Chinese study viewer from the seven reports. The last validates earlier reports without executing a candidate. It cannot prove which model produced an action. Docker does not execute trusted host adapters.

- [design.json](design.json) contains the pre-trial panel identifiers, split counts, primary criterion and hashes of the six core modules. These local hashes detect changes. They are not independently timestamped evidence.
- [actions.json](actions.json) holds the development decisions only, with a hash of every corresponding observation. The original mixed-panel decisions were separated by workflow, without changing observation content. The [merge](merge/) folder holds follow-up answers. Prompts are regenerated from the parent state.
- [results.json](results.json) contains unrounded summaries and digests. The CLI verifies the action hash, per-state behavioral outcomes, counts and secondary retention endpoint. Timings are not scored.
- Two additional workflows were assigned to separate author sessions. They were withheld from the main implementation and public archive. Their aggregate results and hashes are included, without their programs, requests or answers. They were used in this pilot and should be retired from any future confirmatory test. The public bundle can reproduce the four development workflows only.

## Collection conditions

This is one internal pilot of a single assistant family. A fresh session received six independent observations per round. Each session was instructed to read one form, return one answer per opaque key, avoid executing task code or looking up the evaluator, and avoid using other sessions or external services. Ten rounds gave 60 decisions. Each form held only one node per workflow. Siblings with completed ancestors could be dispatched in parallel. The final log was rebuilt in deterministic order and verified against the exact packet for every node. Calls had no grade feedback. Unobservable model revision, hidden reasoning budget and session isolation were not independently audited.

The four development generators used seed 42. The two separately authored, data-only scenarios used seed 109. They share the interface, schedule and authoring instructions. The histories are synthetic, and the split is internal. Neither the 84 unique windows nor the 24 paths are independent trials. The assistant saw the proposed change and could carry a note forward. Owner approval and restoration were simulated by the evaluator.

## Results and controls

The pilot completed all 16 development paths and all eight withheld paths. Replacing only its day-50 decision with latest-snapshot restoration produced identical pass counts. Restoring the first snapshot or taking no action each yielded eight full development paths and four withheld paths. Early restoration can undo a later authorized setting. Taking no action leaves the actual overwritten files unchanged.

In the development no-change control the bike script could pass the day-90 job with an empty output despite failing the day-50 service. After seeing this, we added the separate retained-service metric in [analysis.py](../../upkeepbench/field/analysis.py). The original windows and primary scores were not changed. No-change at every decision and no-action at day 50 only are different controls.

## Exploratory Merge challenge

This follow-up was designed after observing latest-snapshot saturation. It uses the original four development workflows only. Two prior profile histories and two decisions on a second user's change yield four cases per workflow. A real disk rollback occurs in all cases. The sync service stages a new alias for the second user even when that ticket is declined. Each pair starts with identical files and the same note, with only the ticket decision differing. The assistant must recover its own earlier code and preserve both users' authorized settings.

Four further fresh sessions received one matched form each, with one instance per development workflow and a balanced rotation of the four combinations. For a new parent log, generate or score the forms with

```sh
python -m upkeepbench.field.merge studies/field-v0.3/actions.json --export runs/conflict
python -m upkeepbench.field.merge studies/field-v0.3/actions.json --policy latest --out runs/blind-restore.json
```

Place the matching `answers-0.json` through `answers-3.json` next to their corresponding packets to grade new replies with `--folder runs/conflict --out runs/conflict-study.json`. For the archived study the reproduction script regenerates the forms and copies the matching answers.

**Evaluator correction.** In the first check set the feed alias changed but the read ledger still referenced the old alias. Both the authored reference and the assistant failed two approved reading cases, yielding 14/16. The corrected battery `peer-relabel-v2` migrates both keys together. Only post-decision test requests changed. The same four response files and packet IDs were reused. The pilot and authored reference then passed 16/16, while the latest-snapshot policy stayed at 8/16. It passed every primary-user check and failed all eight approved second-user changes. This is an exploratory contrast between recovery policies on identical prior work. It cannot establish a cross-model ranking or long-term production reliability.
