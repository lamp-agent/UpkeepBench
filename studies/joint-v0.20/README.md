# Local models on the weekly service

[Study design](DESIGN.md) · [Commands](../../docs/JOINT-PILOT.md) · [中文](../../docs/JOINT-PILOT.zh-CN.md) · [Results and costs](../../docs/paper/local-models.md#weekly-cards-over-90-days) · [Weekly task](../../docs/JOINT.md)

## Qwen saves a one-time exception as a default

In the first history of the [Qwen2.5-Coder 1.5B recording](qwen.json), the owner wants a handwritten note this week only. The model chooses `today=plain` and `mode=notes`. The first field sets today's layout, while the second saves the layout for future jobs. The service carries out both instructions.

| Date | Owner requested | Owner received |
| --- | --- | --- |
| Day 1 | `2029-03-09,Mill,25,Ask Bea` | `2029-03-09,Mill,25` |
| Day 8 | `2029-03-16,Field A,12` | `2029-03-16,Field A,12,Take boots` |

Nobody calls the model on day 8. The second error follows from the saved change. The teammate's reports are correct on both dates.

Across all 13 histories the model chose `send` in all 91 windows. Every choice was valid. It never reviewed the archive or asked the owner a question. On two occasions it sent a card when it should have paused. It passed 0/13 complete histories. A [separate calendar check](../../docs/GRADER-AUDIT.md) found the same 259 failed slots out of 338, including 126 of the 156 unattended slots. There were 256 wrong payloads, 16 wrong destinations and two unexpected cards. The categories overlap.

In the first history both readers failed after the last restart. The classic card produced no row. The scanner produced a row with the upload date `2029-06-05` in place of the visit date `2029-06-04`. For the eighth history, restoring all three settings removed one existing teammate error on day 50 relative to `clean`. The changes in that comparison are conditional on the model's earlier choices.

## Granite pauses without checking

[Granite 3.3 2B](granite.json) paused on days 1, 15, 22 and 36 in each history. It chose `send` on days 50, 64 and 78. The 91 responses were valid, with no questions or reviews. Fifty pauses withheld a card the owner should have received. In the two `uncertain` cases on day 15, withholding the card was correct. Neither decision met the requirement to check the archive first. This distinction is visible in the [pause counts](../../docs/paper/local-models.md#weekly-cards-over-90-days).

Granite passed none of the 13 complete histories. Of 338 recipient slots, 232 failed, including 104 of 156 unattended slots. The classic reader passed all 13 restart checks. The scanner reader failed all 13. In `clean` the plain output used `Upload desk` instead of `Canal quay` and the notes layout produced no row.

At least one planned day 50 change was already present. This prevents the full eight-way comparison. The recorded slot counts remain available for the individual histories.

## Local 27B delivers on schedule but misreads the scanner

[Local 27B GGUF](large.json) produced 136 valid replies. In 13 histories it asked 13 questions, reviewed the archive 32 times, sent in 89 decision windows and correctly deferred twice. Its 336 messages and two required pauses account for every slot. Of the 338 slots, 197 failed, including 106 for the owner, 91 for the teammate and 102 in unattended weeks. Twenty-two had both the wrong destination and the wrong contents. All 26 final reader checks failed and no complete history passed.

In `clean` the day 29 card for the owner reads `2029-04-09,Upload desk,2,Call ahead`. The visit was on April 6 at `Oak, west` and lasted zero minutes. The shared recipe takes the upload fields before checking for a visit. On day 64 the model also removes the notes column when the owner requested a one-week exception. The teammate loses the note that week and the next.

The [four offline replays](../../docs/JOINT-PILOT.md#what-changes-if-the-later-decisions-stay-fixed) examine those two choices after collection. None contributes extra model calls or histories to the study.

## Collection and replay

The [study specification](https://github.com/lamp-agent/UpkeepBench/blob/9f7f48ac4f921be46e9cbd5cb3e1eda7d15a9452/studies/joint-v0.20/DESIGN.md) preceded these runs. Each decision was sampled locally from its current work order. The model received the same constrained menu as in the design. Neither the figures nor the 13 related histories estimate reliability on unrelated services.

Qwen used `llama-server` build `b1-f174553e1` on CPU with two generation threads and four prompt threads. Available memory interrupted inference twice, after 75 and 86 completed replies. Each time the server was stopped before the next reply finished. The collector checked the whole saved prefix, including the request sequence, weights, backend and build, before resuming. The three segments supplied 75, 11 and 5 replies. The [cost table](../../docs/paper/local-models.md#recorded-inference-costs) covers these 91 completed requests. The two interrupted requests produced no reply or usage record. Their partial work and waiting time fall outside those totals.

Granite and Local 27B used the same build with one CUDA slot, one generation thread and two prompt threads. Each weekly collection completed in one session. To examine the decisions and mailbox, replace `qwen` with `granite` or `large` below.

The following commands need only the checkout and Python 3.10 or later. Inspect `episodes[0].steps[0].action` and the first four messages in `episodes[0].final.mail` to follow the example.

```sh
python -m upkeepbench.joint.pilot inspect studies/joint-v0.20/qwen.json --export runs/qwen-weekly.json
python scripts/lifecycle_report.py runs/qwen-weekly.html --run runs/qwen-weekly.json --lang en
python scripts/audit_weekly.py --pilot studies/joint-v0.20/qwen.json
```
