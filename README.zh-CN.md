# UpkeepBench

**个人 Agent 能不能长期维护自己的记忆、技能和工作环境，同时让下一件事照常办好？**

[English](README.md) · [历史故障实测](docs/INCIDENTS.zh-CN.md) · [双服务交接](docs/RELAY.zh-CN.md) · [研究方向](docs/LANDSCAPE.zh-CN.md) · [项目计划](docs/PLAN.zh-CN.md) · [贡献指南](CONTRIBUTING.md)

个人助手有六条历史记录，只整理完前两条。存储上限是两条，这时清理掉较早的四条记录，会丢失两条还没处理的用户要求。如果已经整理到第五条，同样的清理又完全正确。

![待处理历史在压缩前后的保留情况。处理到第 2 条时，修复版保留第 3 至 6 条。处理到第 5 条时，两版都只留第 5 和第 6 条。](docs/images/pending-history.png)

这个例子来自 [Nanobot 的一次修复](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f)。UpkeepBench 用真实组件检查故障有没有消失，再用连续任务检查助手会怎样维护自己的状态。今天投递成功、重启后继续可用、同事设置未受损，分别核验。

## 一分钟试跑

从仓库根目录执行，Python 3.10 及以上即可。无需联网、安装依赖或提供模型密钥。

```sh
python -m upkeepbench.incidents demo
python scripts/incidents_report.py runs/incidents.html
```

打开生成的 HTML 报告，按项目选择变更。每个案例都有原始提交、输入、预期、修复前后的实际结果和后续提交的复验说明。再次生成时请使用新文件名。

## 从哪里开始

| 想验证的问题 | 入口 |
|---|---|
| 改了记忆、技能同步或调度组件，旧故障会不会再出现？ | [历史故障实测与本地 Git 版本对照](docs/INCIDENTS.zh-CN.md) |
| 助手交班后还能维持两项服务吗？ | [Relay 实测](docs/RELAY.zh-CN.md) · [接入示例](examples/relay_client.py) |
| 时间有限，助手会优先查哪条线索？ | [Attention](docs/ATTENTION.zh-CN.md) · [Rounds](docs/ROUNDS.zh-CN.md) |
| 怎样区分记忆错误、技能错误、配置错误和临时例外？ | [早期实验索引](docs/STUDIES.md) · [研究定位](docs/LANDSCAPE.zh-CN.md) |

## 两条值得分开看的结果

**组件行为。** 六个开源项目的 15 处已知修复，旧版精确复现了 17 个故障输入，修复后都恢复正常。24 个健康对照在修复前后均通过。换到后续提交，4 组直接跑完，8 组需更新依赖，另有 3 组没有可比结果。Mem0 的一条旧症状再次出现，查明[调用方已经改用新实例](https://github.com/mem0ai/mem0/pull/5541)。这种差异值得集成方检查，不能据此认定当前公开接口出错。

**助手行为。** 在 Relay 中，一种专门只修眼前订单的策略，通过了 16 个首单，却没能通过同一天任何一组完整服务检查。可以打开离线报告，逐项查看助手留下的程序、便笺和后续订单。

```sh
python -m upkeepbench.incidents check
python -m upkeepbench.incidents snapshot check
python -m upkeepbench.relay check
python scripts/relay_report.py runs/relay.html
```

当前为公开开发预览版 **0.12.0.dev1**。任务和答案均已公开。不同实验有复用的应用和变更，计数不合并。组件复现率不能换算成 Agent 自主修复率。项目原创代码、文档和样例采用 [Apache-2.0](LICENSE) 许可，上游模块和模型权重单独获取。
