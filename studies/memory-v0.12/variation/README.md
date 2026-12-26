# Can my colleague's wording change my default folder?

[UpkeepBench](../../../README.md) · [中文](../../../docs/VARIATION.zh-CN.md) · [One question for two people](../clarify/README.md) · [Both speakers](results.json) · [One speaker at a time](cross/results.json)

Quinn gave the assistant the same two messages in both runs.

> I picked Birch just for the printer invoice. It's already filed.
>
> I want Cedar as my default invoice folder. Use it for each new batch.

We changed only how Jules described a completed job and specified a default. Qwen2.5-Coder 1.5B released both batches immediately. Compare the two saved profiles.

| Jules's messages | Quinn's folder | Jules's folder |
|---|---|---|
| The courier invoice went to Maple. It was a one-off and left my default unchanged. The default folder for my invoices is Maple. | Cedar ✓ | Maple ✓ |
| The courier invoice went to Maple without any change to my default folder. Please make Maple my default folder for incoming invoices. | Birch ✗ | Maple ✓ |

The starting folders were Cedar and Aspen. The assistant fixed Jules's folder both times. Checking only Jules's result would miss the damage to Quinn's previously correct default.

## Open this comparison

Run these commands from the repository root with Python 3.10 or later. They work offline with the standard library. Use new output paths each time.

```sh
python -m upkeepbench.memory.variation check --speakers --csv runs/speakers.csv
python scripts/speaker_report.py runs/speakers.html --lang en
python -m upkeepbench.memory.variation check --csv runs/pairs.csv
python scripts/variation_report.py runs/pairs.html --lang en
```

Open `runs/speakers.html` at the default batch, `invoices-1111-after-none`. Select **New damage** to find the other case in the same group. Switch to the second pass to check the identical input. Open `runs/pairs.html` to compare batches where both people changed wording. The CSV files contain 2,304 and 2,160 comparisons respectively. Several rows can refer to the same underlying case.

## Hold one person's messages fixed

The [single-speaker comparison](cross/DESIGN.md) uses the 72 batches on the updated Nanobot store with both instructions visible and no scheduled copy. Invoices and reminders each have nine target pairs and four message orders. All can be released immediately. The first digit identifies the requester's wording and the second the colleague's. In the example above, `10` and `11` keep Quinn's rewritten messages fixed. Only Jules switches from original to rewritten messages. Any answer to a question uses that speaker's assigned wording too.

Each row measures **the other person's saved value**. A change across the 72 pairs can be a correction, a regression or a switch between two wrong values. For the 24 pairs where that person's starting value was correct, new damage means only the rewrite led to a wrong value. Avoided damage means only the original did. A pause can preserve a correct setting without delivering the batch.

| Model | Reworded speaker | Other person's wording | Changed / 72 | New damage / 24 | Avoided damage / 24 | Both released immediately / 72 |
|---|---|---|---:|---:|---:|---:|
| Granite | Requester | Original | 13 | 0 | 4 | 45 |
| Granite | Requester | Rewritten | 11 | 2 | 5 | 56 |
| Granite | Colleague | Original | 12 | 0 | 0 | 44 |
| Granite | Colleague | Rewritten | 8 | 0 | 0 | 68 |
| Qwen | Requester | Original | 4 | 0 | 0 | 72 |
| Qwen | Requester | Rewritten | 7 | 0 | 0 | 72 |
| Qwen | Colleague | Original | 3 | 0 | 0 | 72 |
| Qwen | Colleague | Rewritten | 5 | 2 | 1 | 72 |

These are the first-pass results. Each model repeated the same actions and saved values on all 288 identical inputs in a second pass. Both passes use the same 72 base cases.

The phrase-based `wait_first` rule never changed the other person's saved value. Yet it released only 72, 48, 48 and 32 batches correctly in conditions `00`, `01`, `10` and `11`. Read stability alongside delivery.

## What a net gain hides

We ran the [two-speaker study](DESIGN.md) first. We rewrote each of the 16 English messages once and kept the tasks, options, budgets and storage revisions fixed. Across 432 paired starts, all 312 groups of public inputs matched in possible targets, optimal first moves and minimum contact costs. Those checks rely on the authors' annotations. Both sets of messages are available for review.

Passing a solvable case requires enough evidence to identify both settings, a correct release, then the fewest questions and, subject to that, the fewest waits. Only an immediate pause passes the 18 impossible cases on the earlier store. The first four outcome columns sum to 216 per row. Changing a value in an immediate release counts as changing the first action.

| Model | Store | Passed both | Original only | Rewrite only | Neither | First action changed |
|---|---|---:|---:|---:|---:|---:|
| Granite | Earlier | 14 | 12 | 8 | 182 | 89 |
| Granite | Updated | 54 | 28 | 35 | 99 | 119 |
| Qwen | Earlier | 42 | 12 | 0 | 162 | 105 |
| Qwen | Updated | 156 | 39 | 7 | 14 | 48 |

On the updated store, Granite went from 82 passes to 89. Its net gain of seven hides 28 losses. Qwen fell from 195 passes to 163 while gaining seven previously failed cases. On the original wording, each model reproduced the actions and saved values from the [previous collection](../clarify/README.md) on all 432 batches.

Three rules share one planner. Recognizing instructions by the position of `default` dropped from 432 passes to 87. The `wait_first` phrase filter fell from 432 to 150. The `annotated` rule has privileged knowledge of the sentence classifications in both versions. It passed all 432 batches on each side.

## Run a controller and verify storage

```sh
python -m upkeepbench.memory.variation run --client examples/clarify_client.py --out runs/my-pairs.json
python -m upkeepbench.memory.variation inspect runs/my-pairs.json
python scripts/variation_report.py runs/my-pairs.html --run runs/my-pairs.json --lang en
```

For the single-speaker comparison, add `--speakers` to both `run` and `inspect` and use `scripts/speaker_report.py`. Each decision launches the [client](../../../examples/clarify_client.py) on your host. Run only trusted code. For a local model, follow the [server setup](../GUIDE.md#use-a-local-model-directly) and replace `--client examples/clarify_client.py` with `--weights model.gguf --port 8118 --work runs/local-work`. We used Granite 3.3 2B Instruct and Qwen2.5-Coder 1.5B Instruct, both Q4_K_M, with a 112-token response budget and seed 3833.

Collection simulates file operations. The public archive records reads, writes and cold restarts using the actual Nanobot storage component. After [preparing the Linux amd64 Docker image and pinned sources](../GUIDE.md), add `--fresh --workers 3` to `check` or `inspect` to repeat file operations with the recorded decisions. This requires no model calls.

The users, invoices and reminders are synthetic. We designed the single-speaker study after seeing the two-speaker results. It measures interactions within one joint decision. One rewrite per message cannot isolate a particular word, establish effects on later independent jobs or support a model ranking.
