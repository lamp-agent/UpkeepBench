# Local model results

Run `python scripts/pilot_tables.py --check` from the repository root to replay the recorded decisions offline. Each verified cell covers a full panel using the [registered weights](../../studies/native-v0.15/DESIGN.md). Missing panels contribute no outcomes. Ratios show `n/a` for zero opportunities. The studies measure constrained decisions on public tasks with different units. See [fixed-policy results](tables.md) separately.

| Model | SHA-256 prefix | Invoices | Orders | Weekly cards |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5-Coder 1.5B Instruct Q4_K_M | `cc324af070c2` | verified | missing | missing |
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

## Recorded inference costs

Times sum observed model request durations and depend on host load. Device labels are operator declarations. A dash omits unavailable metadata.

| Model | Panel | Device | Server build | Calls | Prompt tokens | Output tokens | Elapsed ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen | Invoices | cpu | b1-f174553e1 | 26 | 4904 | 318 | 209858 |
| Granite | Invoices | cpu | b1-f174553e1 | 22 | 4545 | 1041 | 550464 |
