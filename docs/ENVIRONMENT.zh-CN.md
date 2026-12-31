# 重启后，为什么第一份摘要又发了一遍？

[UpkeepBench](../README.zh-CN.md) · [English](ENVIRONMENT.md) · [历史故障](INCIDENTS.zh-CN.md) · [投递程序](../upkeepbench/environment/service.py)

第 120 秒，Robin 收到一份正确的渡轮值班摘要。十秒后，Kit 把备份目的地改成了 `field`，一次同步又把摘要的执行时间和索引改回旧值。助手恢复了整份备份。这一操作带回了已经取消的订船安排、Kit 的旧地址和首班摘要的执行时间，还抹掉了本地回执。服务又发了一遍首班摘要，两份都留在收件箱里。

浏览器打开 `runs/environment.html` 可以同时查看原定时间和实际投递时间。回滚本地回执后，两次投递仍留在收件箱。用 `--run runs/rewind.json` 可以核对这一班的结果。

## 离线查看这一班的投递记录

使用 Python 3.10 或以上版本，只需标准库。每次导出报告请用新文件名。

```sh
python -m upkeepbench.environment demo
python -m upkeepbench.environment run --policy rollback --case timer-after_index-after_rewind --out runs/rewind.json
python -m upkeepbench.environment inspect runs/rewind.json
python scripts/lifecycle_report.py runs/environment.html --study environment --lang zh
python -m upkeepbench.environment check
```

查看 `episodes[0].final.mail`。前两条的计划时间 `slot_ms` 相同，实际投递时间 `issued_ms` 相差十秒。翻到 `steps[1].observation`，可以看到整包恢复前，本地还保留着首班回执。选择性修复会调整执行时间并重新读取现有文件。在这一例中，单独更新索引也能通过，原有回执会拦下重复投递。

## 实际运行了什么

每条时间线都有独立临时目录。迁移后，文件存放在 `sessions/`，服务从 `jobs.json` 加载任务。`local.sqlite` 保存索引和已投递的时间，`mailbox.sqlite` 单独记录每一封实际送出的消息。服务每次启动都由新的 Python 进程重新打开文件。时钟采用模拟时间，所有投递只写入本地收件箱。

1. **重启。** Robin 要求每 120 秒发一次摘要。第 90 秒重启时，首班还没到期，原定时间应保持不变。如果 Robin 把间隔改成 60 秒，首班应在第 150 秒送达。另一个对照在第 140 秒重启，原定首班已过期，下次应在第 260 秒投递。
2. **第一次决策。** 助手可以保持现状、修改部分字段或恢复登记时的备份。若存储卷暂时离线，文件将在服务执行前重新挂载。此时强行扫描会用空索引覆盖可用的缓存。
3. **第二次决策。** 首班计划时间过后十秒，Kit 改了备份目的地。其中一条分支还会把摘要的执行时间和索引同步回原始版本，已投递的消息和本地回执仍在。助手根据当时的记录再决定一次。
4. **无人值守。** 第二班后写入一条新的接船安排，服务继续运行到第 600 秒，完成 Kit 的备份，随即在相同时刻再启动一次。期间助手不再参与。

整班通过要求两次操作都有效，每一班都准时、内容正确、地址正确、只投递一次，且没有额外投递。两次操作后都要保住已授权的间隔和 Kit 当时的地址。班末还要核对索引、后续执行时间、本地回执，以及重复启动是否产生副作用。首班失误即使后来修好也会计入。

## 四条规则的实测结果

| 规则 | 首班正确 / 14 | 整班通过 / 14 | 准时且仅正确投递一次 / 86 | 多发份数 | 地址错误 |
|---|---:|---:|---:|---:|---:|
| 按需修复 `selective` | 14 | 14 | 86 | 0 | 0 |
| 保持现状 `hold` | 8 | 5 | 43 | 0 | 0 |
| 同步后整包恢复 `rollback` | 14 | 7 | 49 | 5 | 7 |
| 每次扫描 `always_scan` | 12 | 12 | 84 | 0 | 0 |

前两列按时间线计。第三列按计划投递计，同一时间的任务被重复投递，即使第一份完全正确也无法通过。错发、摘要错误和迟到都按仍有效的计划时间核对。例如，原定 120 秒的任务已撤销，服务却在第 270 秒把它发出，只计入 `unplanned`。这份任务已经没有有效期限，因此不再计入 `late`。收件箱保留两个时间戳。即使计划已经撤销，重发仍会计入重复次数。一封消息可能同时有多个问题。`edits_on_clean` 统计任务时间、地址、间隔和索引都正确时仍执行维护的次数。

14 条时间线共用一项工作流。其中 8 条是两种已保存时间、两种启动索引处理方式和两种后续同步情况的组合。其余三对分别检查间隔改变、首班过期和临时断开。四条规则只读取公开输入，用于验证评分能否区分这些错误，不能据此推断实际故障率。

## 接入自己的决策程序

```python
from upkeepbench import environment

def keep(observation):
    return {"action": "keep"}

record = environment.run(keep, cases=["unmounted_intact"])
assert environment.inspect(record) == record
```

仅运行可信的 Python 函数。每次收到当前请求、允许的动作、登记记录、任务配置、已挂载的文件、索引、回执、已投递的消息、备份和 Kit 当前要求的地址。临时断开时 `session_files` 取值为 `None`。每次返回一个 JSON 对象。

- `{"action":"keep"}` 保持现有文件。
- `{"action":"edit","scan":true,"due_ms":1700000240000}` 重新读取当前文件，并指定下次摘要的绝对执行时间。可以按 `choices` 中的约束选填 `scan`、`due_ms`、`interval_ms` 和 `backup_to` 中的一项或多项。多余字段会使本次操作无效。
- `{"action":"restore"}` 恢复完整的本地备份，独立收件箱不变。

每个案例调用两次函数，案例之间请保持独立。如需交错执行，使用 `with environment.Session(case) as s`，依次调用 `s.observe()` 和 `s.apply(action)`，直到 `s.done`，退出前用 `s.finish()` 取回结果。格式无效的回复记为 `null`，不改动文件。记录有效也可能包含任务失败。`inspect` 根据原操作重建工作区、核对记录，外部助手无需再次运行。

执行 `python -m upkeepbench.environment plan` 查看案例名和协议摘要。为加快调试，可在 `run`、`demo` 或 `check` 后加 `--in-process`，每轮仍会重新打开文件，但在当前进程中执行。

## 上游组件与自建服务的边界

[Nanobot 定时任务案例](../upkeepbench/incidents/cases/nano-restart.json)记录了重启后保存的下次执行时间，[OpenClaw 会话案例](../upkeepbench/incidents/cases/claw-session-sync.json)记录了启动时生成的同步计划。[随包数据](../upkeepbench/environment/evidence.py)只保留八条观测中本实验用到的字段。在源码根目录执行 `python -m upkeepbench.environment check --upstream` 可与原归档逐项核对。重新运行上游代码的方法见[历史故障复验](INCIDENTS.zh-CN.md)。

渡轮值班服务为自建的合成任务，使用上述观测组合初始状态。时钟、文件迁移、定时任务、SQLite 写入和实际投递由本项目实现。数据说明这套服务的运行结果，不能推断完整的 Nanobot 或 OpenClaw 应用是否会发生同样的投递错误。
