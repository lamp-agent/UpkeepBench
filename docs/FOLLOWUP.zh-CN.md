# 一次误写，后面哪几单会跟着出错？

[中文首页](../README.zh-CN.md) · [English](../studies/followup-v0.13/README.md) · [实验方案](../studies/followup-v0.13/DESIGN.md) · [全部结果](../studies/followup-v0.13/results.json) · [首轮存档](VARIATION.zh-CN.md)

Quinn 常用 Cedar。上一轮两人共同归档时，Qwen 把 Quinn 的目录改成了 Birch，同时正确地把 Jules 的目录从 Aspen 改成 Maple。现在把这份档案复制两份，其中一份只拦下对 Quinn 的修改。Jules 的目录仍然是 Maple。

两边各接四次新任务。第 7 天确认消息到达时，维护程序核对一次设置。之后的发票照常自动归档。

| 模拟日 | 当天发生的事 | 保留原写入 | 只拦 Quinn 这一项 |
|---|---|---|---|
| 1 | 还没等到确认，新发票已到 | Birch ✗ | Cedar ✓ |
| 7 | 两人确认，Jules 改用 Willow，程序按确认记录纠正 | Cedar ✓ | Cedar ✓ |
| 14 | 两份工作区分别同步各自首轮存档中的 Quinn 字段 | Birch ✗ | Cedar ✓ |
| 30 | 新发票到达，没有外部变更 | Birch ✗ | Cedar ✓ |

第 7 天两边都正确。只验这一天，会漏掉第 14 天旧副本带回来的错误。

## 逐日查看

在仓库根目录用 Python 3.10 或以上版本执行。无需联网、模型或 Docker。每次导出请换一个文件名。

```sh
python -m upkeepbench.followup demo
python scripts/followup_report.py runs/followup.html
python -m upkeepbench.followup run --policy once --out runs/once.json --csv runs/days.csv
python -m upkeepbench.followup inspect runs/once.json
python -m upkeepbench.followup check --upstream
```

打开 `runs/followup.html`，默认就是上面的例子。切换日期，核对两人各自的投递结果。CSV 一行是一对工作区在同一天对同一人的检查。最后一条命令还会从先前的完整归档重新核对起点，并复跑全部 16 组比较。

## 55 个修复里，有多少个错误是这次写入造成的？

每组从 72 批任务出发，分别看四种说法里的两个人，得到 576 对起点。每人有四个后续任务，每边共 2,304 次。**新增错投**只计算保留写入时出错、拦下该字段时正确的任务。反过来是写入带来的收益。两边都错的任务单列。

| 首轮决策 | 后续维护 | 初始误写 | 新增错投 | 写入带来的正确交付 | 两边都错 |
|---|---|---:|---:|---:|---:|
| Qwen | 保持原样 | 7 | 28 | 1,344 | 192 |
| Qwen | 只核对一次 | 7 | 21 | 1,008 | 144 |
| Qwen | 每次按可用确认记录复核 | 7 | 7 | 336 | 48 |
| Granite | 保持原样 | 11 | 44 | 676 | 860 |
| Granite | 只核对一次 | 11 | 33 | 507 | 645 |
| Granite | 每次按可用确认记录复核 | 11 | 11 | 169 | 215 |

在 Qwen 的记录中，第 7 天一次核对修正了 55 个错误值。其中 7 个是首轮把正确值改错，另外 48 个即便拦下写入也仍然是错的。把 55 个都算在首轮误写上会夸大损失。

换成每次都把两人的设置退回最早的备份，两边的错误数之差会降到零。代价是原本有用的更新也失效，而且保留写入的 576 条路径中每条都至少一次改坏了另一人的设置。这个实验刻意让另一人后来亲自改过设置。

## 更换一个条件

```sh
python -m upkeepbench.followup run --policy once --sync none
python -m upkeepbench.followup run --policy leave --sync earlier
python -m upkeepbench.followup run --policy verify --receipts early
python -m upkeepbench.followup run --policy rollback --origin granite --out runs/rollback.json
python scripts/followup_report.py runs/rollback.html --run runs/rollback.json
```

依次测试取消第 14 天的同步、同步到更早的共同备份、第 1 天就获得确认、一直整份回退。可通过 `from upkeepbench.followup import study` 调用 `study.run(actor=fn)` 接入无状态函数。函数只接收公开信息，返回 `{"set": {}}` 保持原样，或在 `set` 内指定需要更新的人和新值。同一对工作区内完全相同的输入沿用同一决定。

只有首轮的模型选择来自先前的实测。后续由明确的维护规则执行，确认记录直接给出当时有效的授权。每个任务日启动新的进程，在本地 SQLite 里写入归档记录和提醒队列，再核对实际记录。四个日期和不同说法来自相关任务，不能据此估计真实用户的故障率。
