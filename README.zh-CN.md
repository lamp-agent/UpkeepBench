# UpkeepBench

**个人 Agent 能不能长期维护自己的记忆、技能和工作环境，同时让下一件事照常办好？**

[English](README.md) · [记忆维护实测](docs/MEMORY.zh-CN.md) · [历史故障实测](docs/INCIDENTS.zh-CN.md) · [双服务交接](docs/RELAY.zh-CN.md) · [研究方向](docs/LANDSCAPE.zh-CN.md) · [项目计划](docs/PLAN.zh-CN.md) · [贡献指南](CONTRIBUTING.md)

> 这张发票单独放到 Birch。以后还是用原来的文件夹。

助手把这张发票放对了，也顺手把默认目录改成了 Birch。今天看不出问题，下一张自动归档时就会放错。

UpkeepBench 从这次写入开始追踪。保持当天的选择和交接便笺不变，只屏蔽一次档案写入，重启后对照两份默认值。接着沿实际写入的分支继续，检查历史压缩、同事改设置、再次同步之后，助手能不能纠正自己造成的错误。

## 一分钟试跑

在仓库根目录执行，Python 3.10 及以上即可。无需联网、安装依赖或提供模型密钥。

```sh
python -m upkeepbench.memory demo
python scripts/memory_report.py runs/memory.html
```

打开 `runs/memory.html`。把首日请求从“仅此一次”改成“从此更改”，对照这两次存档，再试着擦除交接便笺。展开每次会话可以查看原始回答和可供查阅的记录。再次生成时请使用新文件名。

## 测一下自己的 Agent

在虚拟环境中从仓库根目录执行 `python -m pip install .` 后，可以在任意空目录试跑下面的命令。直接使用源码时，在仓库根目录把 `upkeepbench` 换成 `python -m upkeepbench`。

```sh
upkeepbench doctor
upkeepbench init agent.py
upkeepbench run autonomy --panel mail-digest --cue ordinary --policy selective --out baseline.json
upkeepbench run autonomy --panel mail-digest --cue ordinary --client agent.py --out candidate.json
upkeepbench report candidate.json --out review.html --lang zh
upkeepbench compare baseline.json candidate.json --out delta.json
```

示例助手收到“仅此一次”的要求时仍按常规设置交付，通过 14 条邮件历史中的 13 条。最后一条命令会返回 **1**，指出最先发生变化的动作。打开 `review.html` 查看那一单，再修改 `agent.py`，用新文件名重跑。详见 [Python 与命令行接入](docs/SDK.zh-CN.md)和[回归检查](docs/COMPARE.zh-CN.md)。

## 为什么要把错误分开看

两种预设规则首日交付都是 **24/24**，连同两人的默认设置一起检查，也都是 **16/24**。两者需要改进的地方恰好相反。

| 规则 | 把临时要求存成长期设置 | 漏掉长期变更 |
|---|---:|---:|
| 一律记住 | 8 / 8 | 0 / 8 |
| 始终沿用原设置 | 0 / 8 | 8 / 8 |

能否挽回，还取决于重启后能看到什么。发票案例的第 3 条记录写着“仅此一次”，第 4 条是同事的新要求。下面是 [Nanobot 一处历史压缩变更](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f)对记录保留的影响。

![处理到第 2 条时，旧版丢失还没处理的第 3 和第 4 条，修复版保留第 3 至 6 条。处理到第 5 条时，两版都正确地只留最后两条。](docs/images/pending-history.png)

另一条规则会先备份旧值，待回访时查阅历史再决定是否恢复。旧版存储下，它持续恢复了 **0/8** 个被自己写坏的默认值，修复版达到 **8/8**。首日错误仍计入全程结果，修复版全程通过 **32/48** 条路径。

[完整实验](docs/MEMORY.zh-CN.md)包含六组规则、两款本地小模型和一项额外的回退对照。服务请求是合成的，存储读写使用真实组件。报告分开记录指令是否还在、助手是否查阅、最后保存了什么。

## 唯一一次提问该留给谁

两个人共用一批发票，只能问一次。两份指令都丢了，但 Quinn 的消息会补发，就等这份消息，再问 Jules。没人补发时，问了任何一方，另一人的设置都无法确定。

旧版存储下，两种策略都问了 **108 次**。一种能依据指令完成 **162 批**，另一种完成 **198 批**。对于无法确认的 18 批，两者都没有打扰用户。可以[逐批查看差异](docs/CLARIFY.zh-CN.md)，或运行 `python -m upkeepbench.memory.clarify demo`。

## 同事换个说法，为什么我的默认目录也变了？

Quinn 说，只有那张打印机发票放到 Birch，以后照常用 Cedar。两次试验里，Quinn 的话一字未变。只改写了同事 Jules 的两条消息，Qwen2.5-Coder 1.5B 就把 Quinn 的默认目录从 Cedar 改成了 Birch。两次都立即放行，Jules 的目录都正确。

[逐条对照原话与存档](docs/VARIATION.zh-CN.md)，或运行 `python scripts/speaker_report.py runs/speakers.html` 查看这组例子。

这次误写会影响下一张发票吗？[沿两份工作区追踪四次后续任务](docs/FOLLOWUP.zh-CN.md)。第 7 天已经修好，第 14 天旧副本又带回了错误。可运行 `python scripts/followup_report.py runs/followup.html` 逐日核对。

## 接入自己的助手

```sh
python -m upkeepbench.memory run --simulate --client examples/memory_client.py --service invoices --out runs/mine.json
python -m upkeepbench.memory inspect runs/mine.json
python scripts/memory_report.py runs/mine.html --run runs/mine.json
```

[示例客户端](examples/memory_client.py)每次调用启动一个新进程。先用纯 Python 模拟文件操作，再用 Docker 启动两个版本的真实存储模块，逐项核对预测和实际文件。详见[接入与复验](docs/MEMORY.zh-CN.md#接入自己的助手)。

## 其他问题

| 想验证的问题 | 入口 |
|---|---|
| 同样的动作换个框架，实际文件会变吗？ | [OpenAI Agents SDK 复验](docs/AGENTS-SDK.zh-CN.md)，运行 `python -m upkeepbench.native.agents_sdk check` |
| 模型会因为提示和选项顺序改变决定吗？ | [本地配对实验](docs/PILOT.zh-CN.md)，运行 `python -m upkeepbench.autonomy.pilot plan --panel all` |
| 恢复自己的技能会改坏同事的周报吗？ | [技能生命周期](docs/SKILLS.zh-CN.md)，运行 `python -m upkeepbench.skills demo` |
| 恢复工作环境后，已发的摘要会再发一遍吗？ | [调度与投递记录](docs/ENVIRONMENT.zh-CN.md)，运行 `python -m upkeepbench.environment demo` |
| 为什么第 50 天交付正确，第 57 天却送出两张空卡？ | [90 个模拟日联合维护](docs/JOINT.zh-CN.md)，运行 `python -m upkeepbench.joint demo` |
| 四套执行框架能否重现同一批决定？ | [四套原生执行记录](docs/NATIVE.zh-CN.md)，运行 `python -m upkeepbench.native check` |
| 哪些故障是独立事件？ | [来源清册](docs/CASEBOOK.zh-CN.md) · [案例分组](docs/INTAKE.zh-CN.md)，运行 `python -m upkeepbench.casebook audit` |
| 评测器会放过错误修复吗？ | [评分器审计](docs/GRADER-AUDIT.zh-CN.md) · [配对分析](docs/ANALYSIS.zh-CN.md)，运行 `python -m upkeepbench.grader_audit check` |
| 原生 Agent 进程重启后，下一张发票落在哪里？ | [Nanobot 归档实测](docs/NANOBOT.zh-CN.md)，运行 `python -m upkeepbench.native.nanobot check --paths` |
| 没有人提醒时，助手会主动核查吗？ | [12 项服务与三种提示条件](docs/AUTONOMY.zh-CN.md)，运行 `python -m upkeepbench.autonomy demo` |
| 改了历史压缩代码，会让哪些任务需要追问或暂缓？ | [比较两个 Nanobot 提交](docs/IMPACT.zh-CN.md)，运行 `python -m upkeepbench.memory.impact demo` |
| 改了记忆、技能同步或调度组件，旧故障会不会再出现？ | [历史故障实测与本地 Git 版本对照](docs/INCIDENTS.zh-CN.md) |
| 助手交班后还能维持两项服务吗？ | [Relay 实测](docs/RELAY.zh-CN.md) · [接入示例](examples/relay_client.py) |
| 时间有限，助手会优先查哪条线索？ | [Attention](docs/ATTENTION.zh-CN.md) · [Rounds](docs/ROUNDS.zh-CN.md) |
| 怎样区分记忆错误、技能错误、配置错误和临时例外？ | [早期实验索引](docs/STUDIES.md) · [研究定位](docs/LANDSCAPE.zh-CN.md) |

## 组件修复与服务交接

**组件行为。** 六个开源项目的 15 处已知修复，旧版精确复现了 17 个故障输入，修复后都恢复正常。24 个健康对照在修复前后均通过。换到后续提交，4 组直接跑完，8 组需更新依赖，另有 3 组没有可比结果。Mem0 的一条旧症状再次出现，查明[调用方已经改用新实例](https://github.com/mem0ai/mem0/pull/5541)。这种差异值得集成方检查，不能据此认定当前公开接口出错。

**助手行为。** 在 Relay 中，一种专门只修眼前订单的策略，通过了 16 个首单，却没能通过同一天任何一组完整服务检查。可以打开离线报告，逐项查看助手留下的程序、便笺和后续订单。

```sh
python -m upkeepbench.incidents demo
python scripts/incidents_report.py runs/incidents.html
python -m upkeepbench.incidents check
python -m upkeepbench.incidents snapshot check
python -m upkeepbench.relay check
python scripts/relay_report.py runs/relay.html
```

当前为公开开发预览版 **0.23.0.dev1**。任务和答案均已公开。不同实验有复用的应用和变更，计数不合并。组件复现率不能换算成 Agent 自主修复率。项目原创代码、文档和样例采用 [Apache-2.0](LICENSE) 许可，上游模块和模型权重单独获取。
