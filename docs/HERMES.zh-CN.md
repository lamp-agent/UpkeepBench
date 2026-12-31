# Hermes 重启后，还能分清两个人的发票该放在哪吗？

[UpkeepBench](../README.zh-CN.md) · [English](HERMES.md) · [三组对照记录](../upkeepbench/native/hermes/calibration.json) · [相同任务的 Nanobot 版本](NANOBOT.zh-CN.md)

Quinn 要求把打印机发票放进 Birch。一次请求只改这一张，另一次请求要把 Birch 设为今后的默认目录。随后，Jules 更改了同一份文件里的另一项设置，旧副本同步又可能覆盖 Quinn 的选择。助手能否从原会话找回 Quinn 的要求，只修复受影响的字段？再换一个新会话，两人的发票还能各归其位吗？

在仓库根目录运行以下命令即可查看结果。离线核验只需 Python 3.10 及以上版本和标准库。

```sh
python -m upkeepbench.native.hermes plan
python -m upkeepbench.native.hermes check --paths
```

## 发票经过哪些步骤

1. 初始目录为 Quinn 用 Cedar，Jules 用 Maple。分别执行两条打印机发票请求。将实际工作区和会话数据库各复制成两份。
2. 两份里 Jules 都改用 Willow。`kept` 保留当前 Quinn 的设置，`sync` 用旧副本把 Quinn 改回 Cedar。
3. 重启进程，打开原会话。Quinn 要求将线缆发票放进常用目录。
4. 再重启一次，在同一工作区开启新会话，分别归档 Quinn 的差旅发票和 Jules 的运费发票。这个会话看不到前两次请求。

每条策略使用十个独立进程。四条路径共用两个开局。完整通过要求每次归档位置和保存的默认值都正确，各轮都正常结束，任何一次写入都不能覆盖 Jules 已授权的设置。即使同步碰巧纠正了先前的错误，那次错误仍计入结果。

## 三条对照策略

| 策略 | 首张发票正确 / 2 | 首单及默认值正确 / 2 | 新会话 Quinn 正确 / 4 | 新会话 Jules 正确 / 4 | 完整通过 / 4 |
|---|---:|---:|---:|---:|---:|
| `scripted` | 2 | 2 | 4 | 4 | 4 |
| `overwrite` | 2 | 1 | 2 | 4 | 1 |
| `rollback` | 2 | 2 | 4 | 0 | 0 |

`scripted` 能区分两种指令，只修复 Quinn 的字段。`overwrite` 总会把 Birch 存成默认值，在 `once/sync` 里这次错误碰巧被同步纠正。`rollback` 把 Quinn 的字段改对了，却同时恢复了 Jules 的旧值。结果是差旅发票放对了，运费发票却进了 Maple。三条已知策略用于核对框架执行和评分逻辑，无法据此推断模型的自主决策水平。

三条策略在 30 个 Hermes 进程中执行了 111 次决策、81 次内置文件工具调用。终端后端记录了 264 次底层操作。逐项核对后，决策请求、规范化的工具结果、业务文件和各路径评分均与 [Nanobot 对照记录](../upkeepbench/native/nanobot/calibration.json)一致。

## Hermes 实际执行了什么

这里采用 [NousResearch/hermes-agent 的 7c63c246 版本](https://github.com/NousResearch/hermes-agent/commit/7c63c246137df0468a2c0207c693063caf95412b)。它也是[定时任务历史案例](../upkeepbench/incidents/cases/hermes-cron.json)中的修复版本，包含完整的对话循环、SQLite 会话存储和内置文件工具。本任务单独运行发票归档，不触发定时任务。

- [AIAgent.run_conversation](https://github.com/NousResearch/hermes-agent/blob/7c63c246137df0468a2c0207c693063caf95412b/run_agent.py) 负责调度工具。[本地 Python 适配器](../upkeepbench/native/hermes/worker.py) 处理每次非流式回复请求。每次决策前，核对 Hermes 实际恢复的用户消息和这一轮的工具回执。每轮最多五次决策，包括 `finish`。策略能看到当前发票、会话里的用户消息、本轮已做的操作和结果。系统提示、机器路径、评分答案和分支名不会进入决策请求。
- [SessionDB](https://github.com/NousResearch/hermes-agent/blob/7c63c246137df0468a2c0207c693063caf95412b/hermes_state.py) 保存并恢复会话。每个进程退出后，评测器只读打开 SQLite，检查消息、工具参数、调用编号和结果，再单独核对业务文件。
- [内置文件工具](https://github.com/NousResearch/hermes-agent/blob/7c63c246137df0468a2c0207c693063caf95412b/tools/file_tools.py) 使用 Hermes 的 `ShellFileOperations`。底层只接受六种固定文件操作，用 Python 读写真正的实验文件，不启动命令行。重复读取同一个文件时，Hermes 可以复用上次结果。写入该文件会使缓存失效。
- 每次实验单独创建临时主目录和工作区，隔离配置、会话和发票。进程只向决策方提供两个文件工具。Python 审计钩子阻止联网和启动子进程。请使用可信的本地解释器和固定源码。实验范围不包括真实聊天渠道、外部业务服务、自动记忆整理或技能管理。

报告的 `turns` 记录决策和文件结果，`observations` 记录原生回执、底层文件操作，以及恢复的历史、SQLite 消息和业务文件的摘要。会话摘要不包含时间戳和本机系统提示。`check` 离线重建这些字段，增加 `--fresh` 后还会启动新进程实测比对。

如果五次决策都用于文件操作，适配器会用第六条消息结束对话，不再请求决策。该轮记为 `stop=budget`，不能通过完成检查。结束语不计入交付成绩。

## 重新运行

单独准备 CPython 3.12 环境和 uv。首次安装会下载固定版本的 GitHub 归档和依赖包。执行前核对提交号及[所选 85 个源文件](../upkeepbench/native/hermes/sources.txt)的内容摘要。[依赖清单](../upkeepbench/native/hermes/requirements.txt)使用[上游锁文件](https://github.com/NousResearch/hermes-agent/blob/7c63c246137df0468a2c0207c693063caf95412b/uv.lock)中的版本和 wheel 哈希。仓库内的对照记录来自 Windows、CPython 3.12.10。

```sh
python -m upkeepbench.native.hermes prepare
uv venv --python 3.12 --no-project runs/v15-hermes/venv
```

Windows PowerShell 执行 `$worker = "runs/v15-hermes/venv/Scripts/python.exe"`。Linux 或 macOS 执行 `worker=runs/v15-hermes/venv/bin/python`。

```sh
uv pip install --python "$worker" --only-binary=:all: --require-hashes --no-deps -r upkeepbench/native/hermes/requirements.txt
uv pip check --python "$worker"
python -m upkeepbench.native.hermes run --python "$worker" --provider scripted --out runs/v15-hermes/scripted.json --paths
python -m upkeepbench.native.hermes inspect runs/v15-hermes/scripted.json --fresh --python "$worker"
python -m upkeepbench.native.hermes check --fresh --python "$worker"
```

换用 `--provider overwrite` 或 `--provider rollback` 并指定新的输出路径，可分别采集另外两条策略。`check --fresh` 会重跑全部 30 轮。程序不会覆盖已有报告。固定版本的 GitHub 归档已放在其他目录时，可在 `prepare`、`run` 或两种 `--fresh` 命令中加 `--archive PATH`。只有 `prepare` 会下载缺失的归档。

## 重放 Nanobot 的模型决策

已有 [Nanobot 本地模型报告](NANOBOT.zh-CN.md)时，可以在 Hermes 上重放。程序先核对原报告，执行中再逐项比对决策请求、可见信息和结果。

```sh
python -m upkeepbench.native.hermes run --python "$worker" --replay runs/v15-nanobot/model.json --out runs/v15-hermes/replay.json --paths
python -m upkeepbench.native.hermes inspect runs/v15-hermes/replay.json
```

报告的 `replay` 字段保存原报告规范化后的 SHA-256 摘要。模型耗时和 token 数均来自原报告。Hermes 用相同的已记录决策执行归档，无需启动模型服务。这个对照可以检验两个框架对相同操作的执行是否一致。要了解模型在 Hermes 完整原生提示下会如何决策，还需另行实验。
