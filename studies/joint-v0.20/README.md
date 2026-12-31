# When the assistant saves the exception as a default

[Study design](DESIGN.md) · [Commands](../../docs/JOINT-PILOT.md) · [中文](../../docs/JOINT-PILOT.zh-CN.md) · [Results and costs](../../docs/paper/local-models.md#weekly-cards-over-90-days) · [Weekly task](../../docs/JOINT.md)

In the first history of the [Qwen2.5-Coder 1.5B recording](qwen.json), the owner wants a handwritten note this week only. The model chooses `today=plain` and `mode=notes`. The first field sets today's layout, while the second saves the layout for future jobs. The service carries out both instructions.

| Date | Owner requested | Owner received |
| --- | --- | --- |
| Day 1 | `2029-03-09,Mill,25,Ask Bea` | `2029-03-09,Mill,25` |
| Day 8 | `2029-03-16,Field A,12` | `2029-03-16,Field A,12,Take boots` |

Nobody calls the model on day 8. The second error follows from the saved change. The teammate's reports are correct on both dates.

Across all 13 histories the model chose `send` in all 91 windows. Every choice was valid. It never reviewed the archive or asked the owner a question. On two occasions it sent a card when it should have paused. It passed 0/13 complete histories. A [separate calendar check](../../docs/GRADER-AUDIT.md) found the same 259 failed slots out of 338, including 126 of the 156 unattended slots. There were 256 wrong payloads, 16 wrong destinations and two unexpected cards. The categories overlap.

In the first history both readers failed after the last restart. The classic card produced no row. The scanner produced a row with the upload date `2029-06-05` in place of the visit date `2029-06-04`. For the eighth history, restoring all three settings removed one existing teammate error on day 50 relative to `clean`. The changes in that comparison are conditional on the model's earlier choices.

## Collection and replay

The [study specification](https://github.com/lamp-agent/UpkeepBench/blob/9f7f48ac4f921be46e9cbd5cb3e1eda7d15a9452/studies/joint-v0.20/DESIGN.md) preceded these runs. Each decision was sampled locally from its current work order. The model received the same constrained menu as in the design. Neither the figures nor the 13 related histories estimate reliability on unrelated services.

Qwen used `llama-server` build `b1-f174553e1` on CPU with two generation threads and four prompt threads. Available memory interrupted inference twice, after 75 and 86 completed replies. Each time the server was stopped before the next reply finished. The collector checked the whole saved prefix, including the request sequence, weights, backend and build, before resuming. The three segments supplied 75, 11 and 5 replies. The [cost table](../../docs/paper/local-models.md#recorded-inference-costs) covers these 91 completed requests. The two interrupted requests produced no reply or usage record. Their partial work and waiting time fall outside those totals.

The following commands need only the checkout and Python 3.10 or later. Inspect `episodes[0].steps[0].action` and the first four messages in `episodes[0].final.mail` to follow the example.

```sh
python -m upkeepbench.joint.pilot inspect studies/joint-v0.20/qwen.json --export runs/qwen-weekly.json
python scripts/lifecycle_report.py runs/qwen-weekly.html --run runs/qwen-weekly.json --lang en
python scripts/audit_weekly.py --pilot studies/joint-v0.20/qwen.json
```
