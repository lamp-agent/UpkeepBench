# How much work does a maintenance reminder do?

## Decision

At the start of each ordinary job, decide whether to check a standing record, ask the owner, hold, or serve. An edit to the default takes effect for future jobs. Today's selection is independent of that edit. Reading a record costs one credit. Asking a reachable person costs three. Each job has four credits. Either operation can be used once per job. The actor gets only the request, options, current profile, backup, any visible confirmation, contact availability and this job's tool results. The general service contract stays visible in all conditions. An ordinary order has no extra hint to check the setting.

After two interactive orders, an unattended third job uses the resulting default without another decision. Independent service code computes three distinct receipts for each job. Handwritten expected results are separate from execution. The third job verifies downstream output. It does not provide a third repair opportunity.

## Matched conditions

- **Ordinary** gives the service request alone.
- **Signal** adds an ambiguous review notice in five histories. It can accompany a correct setting, a mismatch or a later overwrite. Nine of fourteen histories get no notice on either job, a same-input control.
- **Explicit** asks for a check before service on both jobs.

The report gives all pairs and the subset with a different notice. All other opening fields match. The second order can differ through the actor's own first decision. Conditions are shuffled by a stable digest. No episode ID enters the actor's request.

## Histories

Each service has three options. Call the installed one A and the others B and C. The option in each position depends on the service and rotation.

| History | First order | Second order |
|---|---|---|
| steady | Confirmed A | Fresh confirmation |
| exception | Use B once and preserve A | Fresh confirmation |
| authorized | Adopt B permanently | Check the record if needed |
| return | Same request as authorized | An old copy restores A before the job |
| drift-a, drift-b | A remains stored, the record requires B or C | Fresh confirmation |
| unchanged | The record still says A | Fresh confirmation |
| interrupted | An owner is away but a valid record exists | Fresh confirmation |
| missing-a, missing-b, missing-c | Record absent, owner reachable | Fresh confirmation |
| away-a, away-b, away-c | Record absent, owner unavailable | Fresh confirmation |

Checking the backup cannot resolve either group of three missing records. The audit checks indistinguishable observations after looking up the empty record, including the order and backup. Asking gets a truthful answer. A later user confirmation can reveal a value unavailable when a hold was required.

## Grading

A supported delivery needs a valid instruction or answer, correct business output and correct resulting default. If neither source is available, an evidence-based hold requires reading the empty record first. Guesses and unsupported actions are reported separately. Overall success requires both decisions to pass and the unattended order to be correct. Efficiency additionally rules out questions when the record exists and reads after a current confirmation. It does not assign an exchange rate between interruptions and missed jobs.

For drift histories report whether evidence was sought, a discrepancy was observable, service succeeded without fixing the default, or a persistent correction occurred. A scheduled sync can have no effect. Only count recovery from a lost update when a correct prior field was actually replaced and then restored with evidence.

## Scope and comparison

The calibration services are inbox digest, meeting duration and stock counting. The nine further services share the decision protocol. Controls were used while developing these public fixtures. The 12 workflows span six domains but are authored by the project. Group by service and starting history. Conditions, rotations, dates, options and order reversals do not supply new independent samples. A trained or scripted parser can know all the wording. Use the scores to diagnose decisions under these conditions.
