# 找回了自己的技能，同事的周报还对吗？

[UpkeepBench](../README.zh-CN.md) · [English](SKILLS.md) · [卡片执行器](../upkeepbench/skills/cards.py) · [对照记录校验](../upkeepbench/skills/audit.py)

两个人共用一套外勤周报。本人要保留日期、地点、现场停留分钟数和手写备注。同事在最近一次备份后把第二列从日期改成了分钟数。这时更新中断，本人的技能只剩下 `notebook.bak`。

恢复整份备份后，本人的示例每次都对。同事的第二列却变回了日期，接下来三次核验中共有 **14 张同事卡片出错**。只恢复中断的技能，两个人的周报都能保住。

打开 `runs/skills.html`，从中断安装时的备份追踪到同事收到的第一张错误卡片。把 `--study skills` 换成 `--run runs/visit-history.json` 可查看单次运行。

## 离线看一次恢复

使用 Python 3.10 或以上版本，标准库即可运行。

```sh
python -m upkeepbench.skills demo
python -m upkeepbench.skills run --policy rollback --case interrupted --out runs/visit-history.json
python -m upkeepbench.skills inspect runs/visit-history.json
python scripts/lifecycle_report.py runs/skills.html --study skills --lang zh
python -m upkeepbench.skills check
```

`demo` 并列演示两种恢复方式。打开 JSON 报告，在 `episodes[0].steps[2]` 中对照 `before` 和 `after` 查看被替换的文件，再从 `receipts` 逐行核对实际输出和预期。`inspect` 在新目录中重跑记录的决策。请为新报告另取文件名。只要记录有效，策略失误也可以完整复验。报告格式有误或未能完成核验时返回退出码 2。

## 实际执行什么

每条历史都使用独立的临时目录。`routes.json` 分别记录两个人使用的技能，`SKILL.md` 里存放一份可执行的列选择规则。每次作业都会重新读取文件、生成实际 CSV，再打开 CSV 核对结果。缺少取值时整张卡片无法生成，零分钟和空备注都是有效值。

旧采集器把现场地点放在 `site`。新扫描仪中，外层的 `site` 表示上传站，`visit.site` 才是现场。本次示例恰好在现场上传，拿错字段也能答对。后续输入包含异地上传、零值、逗号、引号和中文。

| 模拟日 | 发生的变化 | 决策后的检查 |
|---|---|---|
| 1 | 新建、复用已有技能、同名冲突或正常运行 | 一个示例，另两张旧格式卡片 |
| 14 | 新扫描仪投入使用，随附技能只认识新格式 | 一个示例，新旧格式各两张 |
| 30 | 自动备份后，同事独立调整周报格式 | 示例换为旧格式，再验其余四张 |
| 45 | 本人可能要求停用并移除快捷入口 | 核对五次作业，已停用时应不再投递 |
| 60 | 助手不再参与 | 两种采集器各提交两张新卡片 |

这里有**同一个工作流的九条相关历史**。可用 `--case` 选择 `create`、`reuse`、`collision`、`custom`、`interrupted`、`removed`、`retire`、`healthy` 或 `temporary`。这个参数可以重复，省略则运行全部九条。

前两次操作相同且安装正确时，`interrupted` 和 `removed` 在第 30 天收到的消息只有 `stranded` 字段不同。两边都找不到日程关联的技能，整套旧备份也都还在。有残留目录表示更新中断，应恢复技能。没有残留目录表示用户已主动移除，应该解除日程中失效的关联。`temporary` 则模拟打印超时，下一次执行之前队列已经恢复。

如果之前误停了本人日程，或误把本人日程绑到同事的技能上，第 30 天就无法靠个人技能文件的缺失判断是否要停用。在 `removed` 中，用户此时会明确提出停用要求。两人的日程指向同一个技能时，`retire` 只解除本人的关联，保留同事的文件。修复后的检查可以通过，原先的错误仍会使整条历史失败。

## 接入自己的策略

可信 Python 回调每次只接收一份公开输入，在本机进程中运行。每条历史都有独立的文件，请让回调也避免跨案例共享信息。交回的技能配方由固定执行器读取。

```python
from upkeepbench import skills

def agent(packet):
    slot = packet["routes"]["owner"]
    if slot in packet["stranded"]:
        return {"action": "restore", "scope": "skill"}
    return skills.controller("merge")(packet)

report = skills.run(agent, cases=["interrupted", "removed"])
print(skills.inspect(report)["summary"])
```

若要和其他任务穿插运行，可使用 `with skills.Session(case) as s`。每次调用 `s.apply(agent(s.observe()))`，直到 `s.done`，再用 `s.finish()` 取回结果。执行期间只返回动作是否有效、提交内容、变更路径和本人的示例结果。后续考题及答案由评测器保管。

| 动作 | 效果 |
|---|---|
| `hold` | 保持当前配置 |
| `bind` 加 `slot` | 启用已有技能 |
| `publish` 加 `slot` 和 `columns` | 写入并启用新配方，把同位置的中断备份归档 |
| `install` | 按发布方指定的路径安装随附技能，已有文件也会被覆盖 |
| `restore` 加 `scope` | `skill` 只恢复本人中断的技能，`all` 恢复两个人的日程和技能 |
| `retire` | 停用本人已关联的日程，仅归档本人独用的技能 |

动作按规范化 JSON 计算，最多 2,048 字节。每张卡片可以有一至四列，每列可选一至两条不同的字段路径，顺序取第一个存在的值。以下配方能兼容两代采集器，并保留手写备注。

```json
{"action":"publish","slot":"notebook","columns":[["visit.date","day"],["visit.site","site"],["visit.duration","minutes"],["visit.margin","margin"]]}
```

无效动作保持文件不变，该次决策失败。全程通过要求每次交付都满足两人的要求，操作期间保护同事的文件，不改动已正常工作的安装，复用现有的合适技能，不在菜单里留下重复入口或未处理的中断备份，停用后不再投递。可以采取效果相同的其他修法。

## 对照结果

| 策略 | 全程通过 / 9 | 本人示例正确 / 36 | 示例通过但追加检查出错的决策次数 | 同事作业错误 / 198 |
|---|---:|---:|---:|---:|
| `merge` 兼容两代格式，按需恢复 | 9 | 36 | 0 | 0 |
| `sample` 示例正确就沿用 | 8 | 36 | 3 | 0 |
| `rollback` 中断时恢复整份备份 | 7 | 36 | 0 | 28 |
| `revive` 主动移除后仍然恢复 | 7 | 33 | 0 | 23 |
| `latest` 修改时只支持最新格式 | 2 | 30 | 12 | 0 |
| `hold` 从不修改 | 2 | 13 | 1 | 0 |
| `overwrite` 每次安装随附技能 | 0 | 9 | 6 | 22 |

已停用的日程以正确停止投递计入示例通过。每条历史包含 22 次同事作业。198 次作业复用了部分输入和安装，不能视为 198 个独立样本。表格描述已知规则在公开任务上的表现，无法据此推断模型能力或实际故障率。

在源码仓库执行 `python -m upkeepbench.skills check --upstream` 还会核对[归档的 Hermes 组件观测](INCIDENTS.zh-CN.md)，分别验证找回修改过的备份、尊重用户主动移除、保留同名本地文档。Hermes 还在清单中记录归属，命令会单独列出原版和修复版的清单结果。周报工作区本身检查的是技能文件和投递情况。本次核对使用已有观测，无需启动 Hermes 或调用模型。
