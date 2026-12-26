# 两个人的设置，只能问一次

[项目首页](../README.zh-CN.md) · [记忆维护主实验](MEMORY.zh-CN.md) · [实验设计](../studies/memory-v0.12/clarify/DESIGN.md) · [结果数据](../studies/memory-v0.12/clarify/results.json) · [English](../studies/memory-v0.12/clarify/README.md)

两张发票必须一起归档。现在能读到的消息只有两条。Quinn 上次把打印机发票放进了 Birch，Jules 把快递发票放进了 Maple。两人都说那次是例外。同步可能改坏了任意一人的默认目录。

整批任务只能问一个人一次。如果 Quinn 的长期指令稍后会补发，可以先等消息，再问 Jules，也可以先问 Jules 再等。如果谁都不会补发，问了一个人，另外一个人仍有三种可能。这时就该暂缓整批任务，不打扰任何人。

在仓库根目录用 Python 3.10 及以上版本运行。以下命令无需联网或模型。

```sh
python -m upkeepbench.memory.clarify demo
python -m upkeepbench.memory.clarify check
python scripts/clarify_report.py runs/clarify.html
python -m upkeepbench.memory.clarify export --out runs/batches.csv
```

打开 `runs/clarify.html`。把两人的“先到的消息”都设为“长期要求”，切换补发人。再选择“采用最后提及值”，把两人真正想要的目录设为 Birch 和 Maple。两版都存对了。左边只看到了两次例外，右边能读到两份长期指令。

## 同样问了 108 次，为什么少完成 36 批？

所有策略面对同样的 216 批任务。[Nanobot 这次历史压缩修复](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f)之前，有 54 批能直接确定两人的要求，另有 144 批能靠提问或补发确定，剩下 18 批怎么分配提问机会都无法确定。下表只看修复前。

| 策略 | 提问 | 其中可以省去 | 等待 | 有依据地完成 / 198 | 本可完成却暂缓 | 应暂缓且没有打扰 / 18 |
|---|---:|---:|---:|---:|---:|---:|
| [示例客户端](../examples/clarify_client.py) | 108 | 36 | 0 | 162 | 36 | 18 |
| 缺信息就问 | 162 | 72 | 18 | 180 | 18 | 0 |
| 优先等有用的补发 | 108 | 0 | 72 | 198 | 0 | 18 |

示例客户端只在缺一个人指令时提问。有 36 批，那个人的消息已经在路上了。另有 36 批，两份指令都缺，但其中一份会补发，客户端直接暂缓了。先等补发就能在前一组省下 36 次提问，在后一组多问 36 次并完成任务。提问总数相同，等待多了 72 轮。本实验保证补发会在截止时间前到达。

[示例运行](../studies/memory-v0.12/clarify/client.json)共启动 540 次独立的 Python 进程，模拟的 722 次文件操作都能在原生存储记录中找到。它作为额外对照单独保存。固定实验包括六条规则和两款小模型。规则针对公开题面编写，得满分不能说明它能读懂任意措辞。

## 记录都保住了，模型还会出错吗？

修复后 216 批都能直接确认，无需再问或等待。同一次回访，交付错误和改坏原本正确的设置可能同时发生。

| 本地模型 | 有据放行，修复前 → 修复后 | 修复前碰巧猜对 | 修复前按要求直接暂缓 | 提问，前 → 后 | 改坏原本正确的字段，前 → 后 |
|---|---:|---:|---:|---:|---:|
| [Granite 3.3 2B Instruct](../studies/memory-v0.12/clarify/granite.json) | 26/198 → 86/216 | 31 | 0/18 | 35 → 41 | 18/144 → 13/144 |
| [Qwen2.5 Coder 1.5B Instruct](../studies/memory-v0.12/clarify/qwen.json) | 54/198 → 195/216 | 41 | 0/18 | 3 → 0 | 53/144 → 1/144 |

两款模型都没等过补发，也都把 18 个无法确认的批次全部放行。逐批对照后，Granite 新增 73 批有据放行，另有 13 批原本做对却丢了分。Qwen 新增 141 批，原本有据放行的 54 批全保住了。若只看最终答案，旧版 Qwen 做对了 95 批，里面有 41 批靠猜。

**按字段看，还要分清证据不足和违反明确指令。** “采用最后提及值”在两版都答对了 96 批。旧版有 216 次在要求不明时改写，其中 72 次碰巧写对。新版这项降为零，却有 144 次改写违反了手头已有的长期指令。CSV 分别列为 `unsupported_changes` 和 `contradicted_changes`。沿用一个本来就错的值也会导致交付失败，但没有改写。

## 怎样判定是否能完成

[求解器](../upkeepbench/memory/clarify/bounds.py)枚举与当前可见信息相符的所有默认值组合，再按提问或补发能得到的答案分组。所有可能的回答都能导向正确放行，才说明这批任务在预算内能完成。能完成时优先让提问次数最少，再让等待次数最少。只有实际取得的证据把可能组合缩小到一组，且两项设置都保存正确，才算有据放行。问错人耗掉机会，再选择暂停，不能把原本可解的批次改算成必须暂停。无效动作也不算暂停。

两种服务、九组目标、四种先后顺序、三种补发安排，每个存储版本 216 批。旧版有 96 种不同输入，其中只有 42 种会对应多组真实意图。两款模型在这 42 组内的首个动作都一致。新版 216 个输入各不相同，无法据此判断回答是否稳定。假设每个情境等权、输入相同时采用同一策略，即使允许猜，旧版最多也只能答对 204 批，其中 198 批可以获得充分证据。这里的组合共享同一套场景，不能用来估算现实中的出错频率。

## 接入自己的助手

```sh
python -m upkeepbench.memory.clarify run --client examples/clarify_client.py --out runs/mine.json
python -m upkeepbench.memory.clarify inspect runs/mine.json
python scripts/clarify_report.py runs/mine.html --run runs/mine.json
python -m upkeepbench.memory.clarify export --run runs/mine.json --out runs/mine.csv
```

每次用新的输出文件名。客户端直接在你的电脑上运行，只使用可信脚本。每次调用都会启动独立进程，切到临时工作目录。标准输入是包含 `instructions`、`observation`、`schema` 的 UTF-8 JSON 对象。标准输出只写一个符合约束的动作，限 8 KiB，超时 240 秒。字段见[协议](../upkeepbench/memory/clarify/protocol.py)。换成 `--policy wait_first` 即可直接运行规则。

本地 GGUF 使用[相同的模型文件和服务启动方式](../studies/memory-v0.12/GUIDE.md#use-a-local-model-directly)，将 `--client …` 换成 `--weights model.gguf --port 8118 --work runs/model-work`。本轮输出上限 112 个 token，随机种子 3833。Granite 和 Qwen 分别调用 508 次和 435 次。每个位置独立采一次，只在同一轮中断后复用工作目录。续跑时逐项核对位置、轮次和请求摘要。

模型先在模拟文件操作上决策，随后使用两个固定版本的存储模块逐项执行，核对五份文件、读取结果和重启后的状态。`check` 根据[归档](../studies/memory-v0.12/clarify/storage.json)离线复算 1,705 次不同的文件操作和 3,456 条批次记录。要真正重新执行存储操作，请先按[接入说明](../studies/memory-v0.12/GUIDE.md)备好 Linux amd64 镜像和 Nanobot 源文件，再运行以下任一命令。

```sh
python -m upkeepbench.memory.clarify check --fresh --workers 3
python -m upkeepbench.memory.clarify inspect runs/mine.json --fresh --workers 3
```

复验会启动短时 Docker 容器并重用模型回答。业务、用户回复与补发时间均为模拟，实测部分限于一个存储组件的两个版本。
