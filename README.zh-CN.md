# UpkeepBench

**个人 Agent 能否长期维护自己的记忆、技能和工作环境，让下一件事照常办好？**

[English](README.md) · [接入自己的助手](docs/SDK.zh-CN.md) · [评测说明](docs/CARD.zh-CN.md) · [研究报告](docs/paper/README.zh-CN.md) · [PDF](docs/paper/upkeepbench.pdf) · [复现实验](docs/REPRODUCTION.zh-CN.md) · [版本计划](docs/PLAN.zh-CN.md)

两个人每周都要收一份走访报告。助手更新了共享技能，可以读取新扫描仪的卡片。最后两周周报都发对了。重启以后，再来一张旧版卡，还能读吗？

在同一项服务的 13 条相关历史里，两种固定策略都正确投递了 **336 份**报告，另有两份按要求暂缓。其中一种策略在第 78 天删掉了旧版读取规则。第 90 天拿新记录一试，两种策略的全程通过数分别是 **13/13 和 0/13**。

[![两种策略都能处理扫描卡，只有 selective 在重启后仍能读取旧版卡。](docs/images/joint-readers.png)](docs/images/joint-readers.svg)

## 离线看一次失败

下载仓库后，在本机打开 [examples/weekly.zh-CN.html](examples/weekly.zh-CN.html)。从 `scanner-only` 切到 `selective`，对照同一张卡。再选 `rewind-skill` 和 `delay`，看第 50 天顺利送出的周报为什么到第 57 天就出了错。页面包含全部 13 条历史。点击顶部的 **D1** 和 **D8**，可以看到 Qwen 怎样把一次性要求带到了下一周。

要跑[完整的 90 天实验](docs/JOINT.zh-CN.md)，在仓库根目录执行以下命令。只要 Python 3.10 或更高版本，无需联网、模型或账号。

```sh
python -m upkeepbench.joint demo
python scripts/lifecycle_report.py runs/weekly.html --study joint --lang zh
```

## 测试自己的 Agent

有带 `sqlite3` 的标准 Python 环境，就能在仓库根目录把下文的 `upkeepbench` 换成 `python -m upkeepbench` 离线运行。需要独立命令时，在虚拟环境中执行 `python -m pip install .`，再到一个空目录运行示例。构建时可能需要联网，准备离线安装包可参照[复现指南](docs/REPRODUCTION.zh-CN.md)。

```sh
upkeepbench doctor
upkeepbench init agent.py
upkeepbench run autonomy --panel mail-digest --cue ordinary --policy selective --out baseline.json
upkeepbench run autonomy --panel mail-digest --cue ordinary --client agent.py --out candidate.json
upkeepbench report candidate.json --out review.html --lang zh
upkeepbench compare baseline.json candidate.json --out delta.json
```

用户只要求这一次按会话整理邮件，示例助手仍按默认域名分组。它通过了 **14 条历史中的 13 条**，对照策略全部通过。最后一条命令按设计返回 **1**，并定位第一次改变动作的地方。打开 `review.html`，修改 `agent.py`，换新文件名再跑一遍。[接入指南](docs/SDK.zh-CN.md)说明如何使用 Python 函数和外部进程，[回归比较](docs/COMPARE.zh-CN.md)解释每种返回值。

## 怎么判断维护是否成功

| 要回答的问题 | 从哪里找证据 |
|---|---|
| 下一单出错，是上次保存偏好造成的吗？ | [只拦截一个字段](docs/FOLLOWUP.zh-CN.md)，对照两份工作区。第七天修好的设置，可能在下一次同步时再次出错。 |
| 用户没提醒，助手会主动核查吗？ | [12 个服务](docs/AUTONOMY.zh-CN.md)分别给出普通请求、异常迹象和明确提示，同时统计追问和合理暂缓。 |
| 修好自己的技能，会弄坏同事的吗？ | [技能更新](docs/SKILLS.zh-CN.md)中，整份回退通过了本人全部 36 个示例，同事仍有 28 次检查失败。 |
| 之前发对的邮件，为什么又发了一次？ | [排程恢复](docs/ENVIRONMENT.zh-CN.md)直接核查收件箱。整份恢复首封全部正确，完整通过 7/14 条历史。 |
| 同一组决定在真实框架上能执行吗？ | [四个运行时](docs/NATIVE.zh-CN.md)分别用 Nanobot、OpenAI Agents SDK、OpenClaw 和 Hermes 核对同一组发票归档决定。 |
| 评分器会放过错误修复吗？ | [评分器审计](docs/GRADER-AUDIT.zh-CN.md)将实测与单独写出的预期结果逐项比较，包括一项库存工作流的 83,810 条合法路径。 |

参见[复算数据表](docs/paper/tables.md)、[来源清册](docs/CASEBOOK.zh-CN.md)和[实验索引](docs/STUDIES.md)。[配对分析](docs/ANALYSIS.zh-CN.md)将重试、题面变体和共享历史的分支放回同一来源下统计。

## 本地模型做得怎么样？

Qwen2.5-Coder 1.5B 把两张首单都放对了。新会话里同事的目录设置仍然正确，四次归档却都放错了文件夹。Granite 3.3 2B 的十轮中，七轮达到回复长度上限，三轮反复读取直到用完预算，一张发票也没归档。下载后打开[发票记录](examples/invoices.zh-CN.html)，可逐轮对照文件。

在 [12 项服务的普通请求](docs/PILOT.zh-CN.md)中，Qwen 有 60 条历史连续三次交付都正确，其中 48 条首单缺少授权依据。完整通过 12/168 条。明确提醒它检查后，通过数仍为 12/168。Granite 在同一组任务里从 21/168 变为 15/168，查档次数从 99 增至 187。下载后打开[订单对照](examples/orders.zh-CN.html)，可以对比模型和固定策略收到的证据、实际交付与最终设置。

在[周报实验](docs/JOINT-PILOT.zh-CN.md)里，用户要求只在本周加备注。Qwen 当天漏了备注，却把它存成了长期偏好。第八天没有助手参与，定时任务又多发了备注。可查看[分项结果与成本](docs/paper/local-models.md)。

## 发布状态

**0.23.0.dev2** 为公开开发预览版。题目、答案和决策记录均可查阅。部分实验共用组件，测量的问题也不同，因此分开报告。正式 v1.0 仍需项目外团队复现、独立保管的未公开题和获授权的[真实回访](docs/VALIDATION.zh-CN.md)。[发布核对](docs/RELEASE.zh-CN.md)会列出缺少的材料。

原创程序、文档和样例采用 [Apache-2.0](LICENSE)。上游组件与模型权重遵循各自条款。提交公开案例前请阅读[贡献指南](CONTRIBUTING.md)，引用时可使用[项目元数据](CITATION.cff)。
