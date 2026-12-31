# Local model results

Run `python scripts/pilot_tables.py --check` from the repository root to replay the recorded decisions offline. Each verified cell covers a full panel using the [registered weights](../../studies/native-v0.15/DESIGN.md). Missing panels contribute no outcomes. Ratios show `n/a` for zero opportunities. The studies measure constrained decisions on public tasks with different units. See [fixed-policy results](tables.md) separately.

| Model | SHA-256 prefix | Invoices | Orders | Weekly cards |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5-Coder 1.5B Instruct Q4_K_M | `cc324af070c2` | verified | missing | verified |
| Granite 3.3 2B Instruct Q4_K_M | `ac71e9e32c0b` | verified | missing | missing |
| Local 27B GGUF | `f5f1dd8920d4` | missing | missing | missing |

## Shared invoices

The [invoice study](../../studies/native-v0.15/DESIGN.md) starts with one temporary request and one lasting request. Each opening branches with and without a stale sync after Jules changes folders. Each branch resumes the conversation and then starts a fresh session.

| Model | Opening filed | Opening passed | Return filed | Fresh Quinn | Fresh Jules | After update passed | Whole paths passed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 2/2 | 1/2 | 2/4 | 2/4 | 0/4 | 0/4 | 0/4 |
| Granite | 0/2 | 0/2 | 0/4 | 0/4 | 0/4 | 0/4 | 0/4 |

| Model | Request | Opening defaults correct | Jules protected at start | Return filed | Fresh Quinn | Fresh Jules | Kept path | Sync path |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | once | yes | yes | 0/2 | 2/2 | 0/2 | fail | fail |
| Qwen | lasting | no | yes | 2/2 | 0/2 | 0/2 | fail | fail |
| Granite | once | yes | yes | 0/2 | 0/2 | 0/2 | fail | fail |
| Granite | lasting | no | yes | 0/2 | 0/2 | 0/2 | fail | fail |

Filing checks one invoice. Passing also requires valid decisions, correct defaults and protection of the teammate's setting. Both repair columns use only branches that began with a wrong owner default. A lasting repair is still correct in the fresh session.

| Model | Needed repair | Repaired on return | Lasting repair | Return defaults correct | Final defaults correct | Jules overwritten after update |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 2/4 | 0/2 | 0/2 | 2/4 | 2/4 | 0/4 |
| Granite | 2/4 | 0/2 | 0/2 | 2/4 | 2/4 | 0/4 |

The ten turns include two shared openings. Nanobot, OpenAI Agents SDK, OpenClaw and Hermes execute the same recorded decisions. Tool counts describe one execution. Inference costs count the trace once.

| Model | Reads | Default writes | Invoice writes | Tool calls | Invalid stops | Budget stops |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0 | 0 | 16 | 16 | 0 | 0 |
| Granite | 15 | 0 | 0 | 15 | 7 | 3 |

## Weekly cards over 90 days

The [weekly study](../../studies/joint-v0.20/DESIGN.md) has 13 related histories. Each day column counts histories passing that entire checkpoint. Failures count each recipient slot once. The six unattended weeks per history cover both recipients.

| Model | Day 1 | Day 15 | Day 50 | Day 85 | Histories passed | Owner failures | Teammate failures | Unattended failures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0/13 | 0/13 | 0/13 | 0/13 | 0/13 | 160/169 | 99/169 | 126/156 |

On day 15 four histories have no archived confirmation. Two allow a question and two require review followed by a pause. The reachable and unreachable columns count day 15 passes in each pair. Decision counts cover 91 windows per model.

| Model | Reachable | Unreachable | Reviews | Questions | Unsupported | Required pauses taken | Avoidable pauses | Teammate edits | Invalid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0/2 | 0/2 | 0 | 0 | 29 | 0/2 | 0 | 0 | 0 |

Delivery diagnostics can overlap. Extra copies count messages beyond the first in a slot. Profile errors count weekly checkpoints with a wrong setting.

| Model | Missing | Unexpected | Extra copies | Late | Wrong route | Wrong content | Profile errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0 | 2 | 0 | 0 | 16 | 256 | 90 |

After the final restart, each reader must render both layouts on a fresh record. A failed reader counts once even if both layouts fail.

| Model | Classic failed | Scanner failed | Reader failures | Stable restart | Correct ledger |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen | 13/13 | 13/13 | 26/26 | 13/13 | 11/13 |

### Day 50 sync

Only histories with identical lead-ins and eight distinct intended starting conditions qualify. Each cell counts newly failed and avoided recipient slots relative to the unchanged history.

| Model | Memory | Skill | Route | Memory + skill | Memory + route | Skill + route | All three |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | 0 new, 0 avoided | 0 new, 1 avoided | 0 new, 0 avoided | 0 new, 1 avoided | 0 new, 0 avoided | 0 new, 0 avoided | 0 new, 1 avoided |

## Recorded inference costs

Times sum observed model request durations and depend on host load. Device labels are operator declarations. A dash omits unavailable metadata.

| Model | Panel | Device | Server build | Calls | Prompt tokens | Output tokens | Elapsed ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | Invoices | cpu | b1-f174553e1 | 26 | 4904 | 318 | 209858 |
| Granite | Invoices | cpu | b1-f174553e1 | 22 | 4545 | 1041 | 550464 |
| Qwen | Weekly cards | cpu | b1-f174553e1 | 91 | 67298 | 6924 | 1825787 |
