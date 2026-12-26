# 这次提交会让助手多问多少次？

[项目首页](../README.zh-CN.md) · [两人共用一次提问](CLARIFY.zh-CN.md) · [文件记录](../studies/memory-v0.12/impact/observations.json) · [English](../studies/memory-v0.12/impact/README.md)

合并一处历史压缩改动前，可以先检查用户要为这次改动多做什么。让两个 Git 提交分别压缩相同的工作区，重启后核对还读得到哪些消息，再算出哪些任务能直接办，哪些要等消息、问人，或只能暂缓。整个检查无需调用模型。

## 在本地看一次回归

在根目录用 Python 3.10 及以上运行以下命令，可以离线查看实际存储记录。

```sh
python -m upkeepbench.memory.impact demo --out runs/impact.json
python -m upkeepbench.memory.impact inspect runs/impact.json
python -m upkeepbench.memory.impact check
```

| Nanobot 提交 | 直接办理 | 只等补发 | 只问一人 | 既等又问 | 必须暂缓 | 正常对照失败 |
|---|---:|---:|---:|---:|---:|---:|
| 修复前 [`c13df294`](https://github.com/HKUDS/nanobot/commit/c13df29457c287613c8606c4f9005c0b9f18bf68) | 54 | 36 | 72 | 36 | 18 | 0/2 |
| 修复后 [`7fd28c9f`](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f) | 216 | 0 | 0 | 0 | 0 | 0/2 |
| 后续提交 [`6847c70b`](https://github.com/HKUDS/nanobot/commit/6847c70b0e99da5f46742d0666df1f7e07fe936d) | 216 | 0 | 0 | 0 | 0 | 0/2 |
| 后续提交 [`49083148`](https://github.com/HKUDS/nanobot/commit/490831489f589cd9207f455ffa21d904082d0913) | 216 | 0 | 0 | 0 | 0 | 0/2 |

运行 `python -m upkeepbench.memory.impact demo --reverse` 反向比较，程序会返回退出码 1，演示一次真实的退化。旧版在 72 个工作区里各丢两条待处理记录。每个工作区有三种补发安排，共 216 批。其中 162 批办理难度上升，其余 54 批只丢失了已结束的一次性要求，不影响这次交付。后两个提交用到的 37 份源码文件逐字节相同，它们只代表一种后续实现。

## 比较自己的两个提交

准备本地 Nanobot 仓库和 Linux amd64 Docker 环境，使用新输出路径。可以把下面两个完整的提交 ID 换成自己的版本。

```sh
docker pull --platform linux/amd64 python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
python -m upkeepbench.memory.impact compare --checkout ../nanobot --base c13df29457c287613c8606c4f9005c0b9f18bf68 --candidate 7fd28c9f061a3f8d57ccc1b173588e136224321f --workers 3 --out runs/change.json
python -m upkeepbench.memory.impact inspect runs/change.json --checkout ../nanobot --workers 3
```

`compare` 从同一个 Git 仓库里读取两个提交的文件。未提交的修改不会进入测试。程序支持两套已知的导入路径，分别读入 9 或 37 份源码，部分未使用的依赖只保留导入占位。两个版本运行[同一个探针](../upkeepbench/memory/impact/probe.py)，直接核对用户档案原始字节，适用于已经把档案读取移出存储类的版本。

每份工作区在断网容器里压缩，再将五份文件放进一个新容器打开。每个不同提交共启动 148 次，`--workers` 并发数可选 1 至 8。`inspect` 默认离线复算，附上 `--checkout` 会重新运行同一对提交。`check --checkout` 则会重跑公开记录中的四个提交，需要本地仓库中有这四个版本。

| 退出码 | 含义 |
|---|---|
| 0 | 没有新丢失的待处理消息，没有增加办理成本，候选工作区通过完整性检查。历史遗留的缺失可能依然存在。 |
| 1 | 至少一项配对任务变差、待处理消息丢失，或候选版本破坏了工作区。其他任务的进步不能抵消。 |
| 2 | 比较不完整。先查基准工作区、源码依赖、文件格式和运行环境。 |

例如报告里 `changes.worse` 的 `invoices-0000/none`，表示两人都选第一项目录，长期要求先到，没有人补发。可以在 `outcomes[提交].batches` 比较两边可选组合数和最优首步。去掉斜杠及补发安排后，用工作区名在 `evidence.revisions[提交].reads` 找出压缩后和重启后的两份记录，再到 `evidence.views` 查原始文件。

## 这个检查怎么判分

[评分器](../upkeepbench/memory/impact/scoring.py)核对档案、处理进度、消息内容、先后顺序和重启结果。一个人的长期指令丢失时，对这个人保留全部三种可能，避免根据压缩器删掉了哪条消息反推出正确答案。两份正常对照把处理进度设为第 5 条，要求压缩后恰好保留第 5、6 条。完全关闭压缩也会被检出。

[求解器](../upkeepbench/memory/clarify/bounds.py)优先保证正确交付，再尽量少问人、少等待。这里的用户总会如实回答，预定补发一定在截止时间前到达。表格统计的是理想助手根据剩余证据至少要做什么。[模型实测](CLARIFY.zh-CN.md)另行记录助手实际采取的动作。
