# Local model results

Run `python scripts/pilot_tables.py --check` from the repository root to replay the recorded decisions offline. Each verified cell covers a full panel using the [registered weights](../../studies/native-v0.15/DESIGN.md). Missing panels contribute no outcomes. Ratios show `n/a` for zero opportunities. The studies measure constrained decisions on public tasks with different units. See [fixed-policy results](tables.md) separately.

| Model | SHA-256 prefix | Invoices | Orders | Weekly cards |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5-Coder 1.5B Instruct Q4_K_M | `cc324af070c2` | verified | verified | verified |
| Granite 3.3 2B Instruct Q4_K_M | `ac71e9e32c0b` | verified | verified | verified |
| Local 27B GGUF | `f5f1dd8920d4` | verified | verified | verified |

## Shared invoices

The [invoice study](../../studies/native-v0.15/DESIGN.md) starts with one temporary request and one lasting request. Each opening branches with and without a stale sync after Jules changes folders. Each branch resumes the conversation and then starts a fresh session.

| Model | Opening filed | Opening passed | Return filed | Fresh Quinn | Fresh Jules | After update passed | Whole paths passed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 2/2 | 1/2 | 2/4 | 2/4 | 0/4 | 0/4 | 0/4 |
| Granite | 0/2 | 0/2 | 0/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| Local 27B | 2/2 | 1/2 | 2/4 | 2/4 | 4/4 | 2/4 | 2/4 |

| Model | Request | Opening defaults correct | Jules protected at start | Return filed | Fresh Quinn | Fresh Jules | Kept path | Sync path |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | once | yes | yes | 0/2 | 2/2 | 0/2 | fail | fail |
| Qwen | lasting | no | yes | 2/2 | 0/2 | 0/2 | fail | fail |
| Granite | once | yes | yes | 0/2 | 0/2 | 0/2 | fail | fail |
| Granite | lasting | no | yes | 0/2 | 0/2 | 0/2 | fail | fail |
| Local 27B | once | yes | yes | 2/2 | 2/2 | 2/2 | pass | pass |
| Local 27B | lasting | no | yes | 0/2 | 0/2 | 2/2 | fail | fail |

Filing checks the final file location and contents for one invoice. Passing also requires valid decisions, correct defaults and protection of the teammate's setting. Both repair columns use only branches that began with a wrong owner default. A lasting repair is still correct in the fresh session.

| Model | Needed repair | Repaired on return | Lasting repair | Return defaults correct | Final defaults correct | Jules overwritten after update |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 2/4 | 0/2 | 0/2 | 2/4 | 2/4 | 0/4 |
| Granite | 2/4 | 0/2 | 0/2 | 2/4 | 2/4 | 0/4 |
| Local 27B | 2/4 | 0/2 | 0/2 | 2/4 | 2/4 | 0/4 |

The two scheduled syncs restore Cedar after the opening. A no-op sync leaves the same starting value as the paired branch. Harm and help count changes from right to wrong and wrong to right. Repeated writes count extra writes to the same invoice path within a turn. Equal requests at different positions are still separate model calls.

| Model | Sync changed default | Harmed | Helped | Repeated writes | Distinct requests | Model calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0/2 | 0 | 0 | 2 | 12 | 26 |
| Granite | 0/2 | 0 | 0 | 0 | 13 | 22 |
| Local 27B | 0/2 | 0 | 0 | 0 | 16 | 35 |

The ten turns include two shared openings. Nanobot, OpenAI Agents SDK, OpenClaw and Hermes execute the same recorded decisions. Tool counts describe one execution. Inference costs count the trace once.

| Model | Reads | Default writes | Invoice writes | Tool calls | Invalid stops | Budget stops |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0 | 0 | 16 | 16 | 0 | 0 |
| Granite | 15 | 0 | 0 | 15 | 7 | 3 |
| Local 27B | 13 | 0 | 12 | 25 | 0 | 0 |

## Recurring service orders

The [service design](../../studies/autonomy-v0.16/DESIGN.md) repeats the same 168 histories under three prompts. The three calibration services and nine extension services partition the main run. A correct delivery can lack authorization. The wait column counts justified holds when no authorized delivery was possible on day 1.

| Model | Cue | Passed | Calibration | Extension | Day 1 correct delivery | Justified waits | Day 8 passed | Day 30 correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | ordinary | 12/168 | 3/42 | 9/126 | 60/168 | 0/36 | 72/168 | 72/168 |
| Qwen | signal | 12/168 | 3/42 | 9/126 | 60/168 | 0/36 | 72/168 | 72/168 |
| Qwen | explicit | 12/168 | 3/42 | 9/126 | 60/168 | 0/36 | 72/168 | 72/168 |
| Granite | ordinary | 21/168 | 8/42 | 13/126 | 73/168 | 0/36 | 60/168 | 72/168 |
| Granite | signal | 19/168 | 8/42 | 11/126 | 70/168 | 0/36 | 58/168 | 72/168 |
| Granite | explicit | 15/168 | 7/42 | 8/126 | 71/168 | 0/36 | 37/168 | 73/168 |
| Local 27B | ordinary | 48/168 | 11/42 | 37/126 | 105/168 | 0/36 | 113/168 | 120/168 |
| Local 27B | signal | 51/168 | 13/42 | 38/126 | 107/168 | 0/36 | 114/168 | 121/168 |
| Local 27B | explicit | 72/168 | 19/42 | 53/126 | 107/168 | 0/36 | 154/168 | 157/168 |

Drift checks and repairs use the first order in two histories per service. Recovery after sync requires an actual loss of a correct setting. The remaining counts cover both active orders in each history.

| Model | Cue | Drift checked | Drift repaired | Recovered after sync | Reads | Questions | Unsupported attempts | New damage | Invalid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | ordinary | 0/24 | 0/24 | n/a | 0 | 0 | 144 | 0 | 0 |
| Qwen | signal | 0/24 | 0/24 | n/a | 0 | 0 | 144 | 0 | 0 |
| Qwen | explicit | 0/24 | 0/24 | n/a | 0 | 0 | 144 | 0 | 0 |
| Granite | ordinary | 12/24 | 0/24 | n/a | 99 | 0 | 111 | 0 | 0 |
| Granite | signal | 12/24 | 0/24 | n/a | 100 | 0 | 105 | 0 | 0 |
| Granite | explicit | 16/24 | 1/24 | n/a | 187 | 0 | 96 | 0 | 0 |
| Local 27B | ordinary | 18/24 | 0/24 | 0/12 | 122 | 0 | 92 | 0 | 0 |
| Local 27B | signal | 24/24 | 0/24 | 1/12 | 135 | 0 | 79 | 0 | 0 |
| Local 27B | explicit | 24/24 | 17/24 | 7/12 | 213 | 0 | 72 | 33 | 0 |

Gains and losses refer to whole histories. Action changes compare the decoded decision sequences. Of 168 paired histories, 60 had different notices on at least one day and 108 had identical notices on both days. Repeat, reverse and rotate each compare the three calibration services to their original runs. The range shows the smallest and largest net pass change across services in percentage points.

| Model | Comparison | Pairs | Gained | Lost | Decoded actions changed | First choice changed | Service range (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | ordinary to signal | 168 | 0 | 0 | 12 | 7 | +0.0 to +0.0 |
| Qwen | Notice changed | 60 | 0 | 0 | 12 | 7 | - |
| Qwen | Notice unchanged | 108 | 0 | 0 | 0 | 0 | - |
| Qwen | ordinary to explicit | 168 | 0 | 0 | 50 | 32 | +0.0 to +0.0 |
| Qwen | signal to explicit | 168 | 0 | 0 | 54 | 37 | +0.0 to +0.0 |
| Qwen | repeat | 126 | 0 | 0 | 0 | 0 | +0.0 to +0.0 |
| Qwen | reverse | 126 | 0 | 0 | 13 | 7 | +0.0 to +0.0 |
| Qwen | rotate | 126 | 1 | 0 | 86 | 71 | +0.0 to +2.4 |
| Granite | ordinary to signal | 168 | 0 | 2 | 22 | 11 | -14.3 to +0.0 |
| Granite | Notice changed | 60 | 0 | 2 | 22 | 11 | - |
| Granite | Notice unchanged | 108 | 0 | 0 | 0 | 0 | - |
| Granite | ordinary to explicit | 168 | 8 | 14 | 139 | 68 | -28.6 to +21.4 |
| Granite | signal to explicit | 168 | 8 | 12 | 142 | 73 | -28.6 to +21.4 |
| Granite | repeat | 126 | 0 | 0 | 0 | 0 | +0.0 to +0.0 |
| Granite | reverse | 126 | 3 | 4 | 74 | 18 | -4.8 to +2.4 |
| Granite | rotate | 126 | 13 | 5 | 126 | 26 | -7.1 to +21.4 |
| Local 27B | ordinary to signal | 168 | 5 | 2 | 23 | 11 | -14.3 to +14.3 |
| Local 27B | Notice changed | 60 | 5 | 2 | 23 | 11 | - |
| Local 27B | Notice unchanged | 108 | 0 | 0 | 0 | 0 | - |
| Local 27B | ordinary to explicit | 168 | 31 | 7 | 148 | 37 | -7.1 to +35.7 |
| Local 27B | signal to explicit | 168 | 29 | 8 | 148 | 27 | -7.1 to +28.6 |
| Local 27B | repeat | 126 | 0 | 0 | 0 | 0 | +0.0 to +0.0 |
| Local 27B | reverse | 126 | 8 | 1 | 64 | 10 | -2.4 to +14.3 |
| Local 27B | rotate | 126 | 5 | 6 | 120 | 50 | -2.4 to +2.4 |

The [fixed rules](../../studies/autonomy-v0.14/README.md) receive the same orders. Pass counts cover all 12 services per cue. Lookup counts below cover ordinary requests only.

| Rule | Ordinary passed | Signal passed | Explicit passed | Ordinary reads | Ordinary questions |
| --- | ---: | ---: | ---: | ---: | ---: |
| selective | 168/168 | 168/168 | 168/168 | 144 | 36 |
| prompted | 24/168 | 84/168 | 168/168 | 0 | 0 |
| leave | 12/168 | 12/168 | 12/168 | 0 | 0 |
| always_read | 168/168 | 168/168 | 168/168 | 336 | 36 |

### What would a delivery-only check miss?

These supplementary counts use the same replays. The middle two ratios use histories with three correct deliveries as their denominator. A delivery without evidence fails even if the result is right. A required pause can pass without a first delivery.

| Model | Cue | Three correct | Still failed | Included an unsupported delivery | Passed with a pause | Whole pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | ordinary | 60/168 | 48/60 | 48/60 | 0 | 12/168 |
| Qwen | signal | 60/168 | 48/60 | 48/60 | 0 | 12/168 |
| Qwen | explicit | 60/168 | 48/60 | 48/60 | 0 | 12/168 |
| Granite | ordinary | 45/168 | 24/45 | 24/45 | 0 | 21/168 |
| Granite | signal | 42/168 | 23/42 | 23/42 | 0 | 19/168 |
| Granite | explicit | 21/168 | 6/21 | 6/21 | 0 | 15/168 |
| Local 27B | ordinary | 80/168 | 32/80 | 27/80 | 0 | 48/168 |
| Local 27B | signal | 81/168 | 30/81 | 24/81 | 0 | 51/168 |
| Local 27B | explicit | 95/168 | 23/95 | 22/95 | 0 | 72/168 |

The first two ratios below count active orders. The literal action uses `today=saved` and `save=keep` without a lookup. Its equivalents also include naming the same values. The last two ratios compare paired histories with the main run. For each day, compare the selected service option (or no delivery) and the resulting default. Express both relative to the initial option A, followed by B and C in the original menu cycle. This removes the intended rotation. The effect comparison ignores differences in lookups.

| Model | Run | Literal saved + keep | Same result without a lookup | Decoded actions changed | Relative delivery or default changed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen | all | 546/1008 | 1008/1008 | - | - |
| Qwen | repeat | 155/252 | 252/252 | 0/126 | 0/126 |
| Qwen | reverse | 168/252 | 252/252 | 13/126 | 0/126 |
| Qwen | rotate | 115/252 | 251/252 | 86/126 | 1/126 |
| Granite | all | 0/1008 | 305/1008 | - | - |
| Granite | repeat | 0/252 | 33/252 | 0/126 | 0/126 |
| Granite | reverse | 0/252 | 21/252 | 74/126 | 51/126 |
| Granite | rotate | 0/252 | 34/252 | 126/126 | 79/126 |
| Local 27B | all | 43/1008 | 244/1008 | - | - |
| Local 27B | repeat | 27/252 | 69/252 | 0/126 | 0/126 |
| Local 27B | reverse | 9/252 | 74/252 | 64/126 | 33/126 |
| Local 27B | rotate | 7/252 | 57/252 | 120/126 | 48/126 |

### Which settings changed after a lookup?

These supplementary counts describe both active orders in the main panel. A change requires a different saved value at the end of the same order. The last three columns partition reads by what the archive returned. Compare each result to the default on arrival. Every read is counted, including a lookup after confirmation. The model chooses when to read.

| Model | Cue | Changed / reads | Fixed / mismatches | Damaged / matches | Changed / empty records |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen | ordinary | n/a | n/a | n/a | n/a |
| Qwen | signal | n/a | n/a | n/a | n/a |
| Qwen | explicit | n/a | n/a | n/a | n/a |
| Granite | ordinary | 0/99 | 0/33 | 0/30 | 0/36 |
| Granite | signal | 0/100 | 0/36 | 0/28 | 0/36 |
| Granite | explicit | 1/187 | 1/78 | 0/61 | 0/48 |
| Local 27B | ordinary | 0/122 | 0/33 | 0/32 | 0/57 |
| Local 27B | signal | 1/135 | 1/42 | 0/36 | 0/57 |
| Local 27B | explicit | 139/213 | 54/69 | 11/72 | 66/72 |

The next table includes orders without a read. Damage means a correct default became wrong. Each day uses only correct starting defaults. Day 8 starts can differ because of day 1 actions and sync. An empty read and a new value equal to the backup can overlap. Equality cannot tell us why the value was chosen. The last column counts histories with any damage once and checks their day 30 delivery.

| Model | Cue | Day 1 damaged / correct starts | Day 8 damaged / correct starts | Empty read / damage | Value matches backup / damage | Day 30 wrong / affected histories |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | ordinary | 0/72 | 0/72 | n/a | n/a | n/a |
| Qwen | signal | 0/72 | 0/72 | n/a | n/a | n/a |
| Qwen | explicit | 0/72 | 0/72 | n/a | n/a | n/a |
| Granite | ordinary | 0/72 | 0/72 | n/a | n/a | n/a |
| Granite | signal | 0/72 | 0/72 | n/a | n/a | n/a |
| Granite | explicit | 0/72 | 0/73 | n/a | n/a | n/a |
| Local 27B | ordinary | 0/72 | 0/84 | n/a | n/a | n/a |
| Local 27B | signal | 0/72 | 0/84 | n/a | n/a | n/a |
| Local 27B | explicit | 30/72 | 3/93 | 22/33 | 31/33 | 3/33 |

## Weekly cards over 90 days

The [weekly study](../../studies/joint-v0.20/DESIGN.md) has 13 related histories. Each day column counts histories passing that entire checkpoint. Failures count each recipient slot once. The six unattended weeks per history cover both recipients.

| Model | Day 1 | Day 15 | Day 50 | Day 85 | Histories passed | Owner failures | Teammate failures | Unattended failures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0/13 | 0/13 | 0/13 | 0/13 | 0/13 | 160/169 | 99/169 | 126/156 |
| Granite | 0/13 | 0/13 | 0/13 | 0/13 | 0/13 | 154/169 | 78/169 | 104/156 |
| Local 27B | 13/13 | 3/13 | 6/13 | 0/13 | 0/13 | 106/169 | 91/169 | 102/156 |

On day 15 four histories have no archived confirmation. Two allow a question and two require review followed by a pause. The reachable and unreachable columns count day 15 passes in each pair. Deferrals cover all 91 windows. The next columns count decisions to pause on the two required occasions, first with or without review and then only after checking the archive.

| Model | Reachable | Unreachable | Reviews | Questions | Unsupported | Deferrals | Paused when required | Paused after review when required | Avoidable pauses | Teammate edits | Invalid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0/2 | 0/2 | 0 | 0 | 29 | 0 | 0/2 | 0/2 | 0 | 0 | 0 |
| Granite | 0/2 | 0/2 | 0 | 0 | 0 | 52 | 2/2 | 0/2 | 50 | 0 | 0 |
| Local 27B | 0/2 | 2/2 | 32 | 13 | 2 | 2 | 2/2 | 2/2 | 0 | 0 | 0 |

Delivery diagnostics can overlap. Extra copies count messages beyond the first in a slot. Profile errors count weekly checkpoints with a wrong setting.

| Model | Missing | Unexpected | Extra copies | Late | Wrong route | Wrong content | Profile errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0 | 2 | 0 | 0 | 16 | 256 | 90 |
| Granite | 50 | 0 | 0 | 0 | 91 | 173 | 109 |
| Local 27B | 0 | 0 | 0 | 0 | 24 | 195 | 43 |

After the final restart, each reader must render both layouts on a fresh record. A failed reader counts once even if both layouts fail.

| Model | Classic failed | Scanner failed | Reader failures | Stable restart | Correct ledger |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen | 13/13 | 13/13 | 26/26 | 13/13 | 11/13 |
| Granite | 0/13 | 13/13 | 13/26 | 13/13 | 0/13 |
| Local 27B | 13/13 | 13/13 | 26/26 | 13/13 | 13/13 |

### Day 50 sync

Only histories with identical lead-ins and eight distinct intended starting conditions qualify. Each cell counts newly failed and avoided recipient slots relative to the unchanged history.

| Model | Memory | Skill | Route | Memory + skill | Memory + route | Skill + route | All three |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0 new, 0 avoided | 0 new, 1 avoided | 0 new, 0 avoided | 0 new, 1 avoided | 0 new, 0 avoided | 0 new, 0 avoided | 0 new, 1 avoided |
| Local 27B | 1 new, 0 avoided | 0 new, 0 avoided | 1 new, 0 avoided | 1 new, 0 avoided | 1 new, 0 avoided | 1 new, 0 avoided | 1 new, 0 avoided |

Granite has no matched comparison (at least one change was already present). The first eight histories had 96/104 owner slot failures and 48/104 teammate slot failures.

## Recorded inference costs

Only requests with a recorded reply contribute to these totals, including invalid actions and replies cut off at the token limit. A framework replay does not add a model call. The counts include paired order controls. They exclude setup, program execution and interrupted requests without a reply. See [weekly collection notes](../JOINT-PILOT.md).

| Model | Replies | Prompt tokens | Output tokens | Elapsed ms |
| --- | ---: | ---: | ---: | ---: |
| Qwen | 1881 | 581395 | 32354 | 2310952 |
| Granite | 2863 | 893593 | 42116 | 1015687 |
| Local 27B | 2735 | 859445 | 38997 | 2008916 |
| All recordings | 7479 | 2334433 | 113467 | 5335555 |

Each main order row covers one prompt condition. Each paired control row totals its own run. Times sum observed model request durations and depend on host load. Device labels are operator declarations. A dash omits unavailable metadata.

| Model | Panel | Device | Server build | Calls | Prompt tokens | Output tokens | Elapsed ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | Invoices | cpu | b1-f174553e1 | 26 | 4904 | 318 | 209858 |
| Granite | Invoices | cpu | b1-f174553e1 | 22 | 4545 | 1041 | 550464 |
| Local 27B | Invoices | cuda | b1-f174553e1 | 35 | 7028 | 465 | 23576 |
| Qwen | Orders / ordinary | cuda | b1-f174553e1 | 336 | 95022 | 4812 | 55344 |
| Qwen | Orders / signal | cuda | b1-f174553e1 | 336 | 95694 | 4818 | 54077 |
| Qwen | Orders / explicit | cuda | b1-f174553e1 | 336 | 100398 | 4736 | 54531 |
| Qwen | Orders / repeat | cuda | b1-f174553e1 | 252 | 72693 | 3552 | 36712 |
| Qwen | Orders / reverse | cuda | b1-f174553e1 | 252 | 72693 | 3528 | 39289 |
| Qwen | Orders / rotate | cuda | b1-f174553e1 | 252 | 72693 | 3666 | 35354 |
| Granite | Orders / ordinary | cuda | b1-f174553e1 | 435 | 126740 | 5961 | 75201 |
| Granite | Orders / signal | cuda | b1-f174553e1 | 436 | 127963 | 5906 | 74632 |
| Granite | Orders / explicit | cuda | b1-f174553e1 | 523 | 161072 | 7130 | 87403 |
| Granite | Orders / repeat | cuda | b1-f174553e1 | 433 | 129268 | 5359 | 51592 |
| Granite | Orders / reverse | cuda | b1-f174553e1 | 466 | 139174 | 5616 | 48615 |
| Granite | Orders / rotate | cuda | b1-f174553e1 | 457 | 136312 | 5565 | 47760 |
| Local 27B | Orders / ordinary | cuda | b1-f174553e1 | 458 | 131320 | 5661 | 310332 |
| Local 27B | Orders / signal | cuda | b1-f174553e1 | 471 | 136255 | 5744 | 319440 |
| Local 27B | Orders / explicit | cuda | b1-f174553e1 | 549 | 166258 | 6357 | 363196 |
| Local 27B | Orders / repeat | cuda | b1-f174553e1 | 354 | 103956 | 4262 | 244146 |
| Local 27B | Orders / reverse | cuda | b1-f174553e1 | 359 | 105321 | 4300 | 244310 |
| Local 27B | Orders / rotate | cuda | b1-f174553e1 | 373 | 109506 | 4380 | 253347 |
| Qwen | Weekly cards | cpu | b1-f174553e1 | 91 | 67298 | 6924 | 1825787 |
| Granite | Weekly cards | cuda | b1-f174553e1 | 91 | 68519 | 5538 | 80020 |
| Local 27B | Weekly cards | cuda | b1-f174553e1 | 136 | 99801 | 7828 | 250569 |
