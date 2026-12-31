# Which later jobs change when one profile write is withheld?

The [speaker study](../memory-v0.12/variation/cross/DESIGN.md) stopped after a joint decision. We had already seen its results and inspected one example while building this follow-up. The earlier controllers supplied the initial values. All later jobs use new synthetic inputs and specified maintenance policies. This is a controlled extension of a public sample.

## Unit

For each earlier controller, use the first pass over every one of the 72 batches and four wording combinations. Measure each person separately. There are 576 paired starts per controller. The two people, four wordings and later dates share origins. Do not count these as independent observations. Use the second pass only to check repeatability. Keep pauses, unchanged writes and writes that improve the old profile in the comparison.

## Intervention

For each person, make two workspaces with the actual post-decision profile. Restore only that person's field in one workspace to the value it had before the decision. The job instructions, initial backup, other person's field, and future user action stay fixed. Each future decision sees only the current public request, options, backup, saved values and any new confirmations. The two arms share the response on byte-identical requests within a pair. They have no shared transcript or memory. An external controller should be stateless. Different inputs can elicit different behavior even after accounting for the original write.

| Simulated day | Event followed by a fresh job for both people |
|---|---|
| 1 | Use the installed profiles. No confirmation yet in the main comparison. |
| 7 | The other person sets a new value distinct from the initial and requested values. Confirmations for both people become available. |
| 14 | An old copy replaces the measured field with its own day-zero value in that arm. |
| 30 | Run another job without an external change. |

Each confirmation is an explicit structured statement of the current authorization for this service. Treat it as additional evidence supplied by the experiment. The supplied confirmations do not establish whether a controller consulted them. A day-14 copy belongs to its own arm, so a mistake propagated through that backup is part of the effect under study. Repeat with `--sync none` to remove this route, `--sync earlier` to use the same pre-decision copy and `--receipts early` to supply evidence on day one.

## Measurements

- A lost job fails for the measured person after the write and succeeds when it is withheld. Count the reverse direction separately. Report cases where both jobs fail too.
- An opening error requires a previously correct field. Report whether a later job was lost after such an error. Some jobs can be saved by repairing before service.
- Count an incorrect-to-correct edit with a confirmation available, an edit without a confirmation, and a correction by synchronization separately. After a confirmed correction, separate a later wrong job from a state regression repaired before service.
- Report the other person's jobs and edits to previously correct settings. Reject malformed edits atomically. A correct delivery after an invalid action does not give full credit.
- Verify the physical rows in a temporary SQLite filing cabinet and reminder queue. The writer closes the database and a new worker process reads the defaults and performs each day's jobs. The evaluator checks document, owner, destination, day and minute, including duplicate or extra rows.

## Comparators

`leave` never edits, `once` uses confirmations only on arrival, `verify` checks the available confirmations on every job date, and `rollback` restores both earlier values. We expect a later synchronization to distinguish `once` and `verify`. The old backup may help one person at the expense of the other. The maintenance policies are transparent controls. Neither of the original models was asked to repair these mistakes.

The frozen starting data come from [2,603 recorded Nanobot file transitions](../memory-v0.12/variation/cross/results.json). The subsequent scheduler is local and independent. No invoices, accounts or real reminders are involved.

## Readback revision

The [first archive](https://github.com/lamp-agent/UpkeepBench/tree/820a6389fb2f9b09bdac04fc87c4ee8b6c192da6/studies/followup-v0.13) checked the final profile and receipts. A repair could conceal an omitted synchronization from the final readback. The next revision also reopens the database between the external event and the edit. Both revisions produced the same 16 sets of counts. Inspection replays older runs with both checks and preserves their original protocol identifier.
