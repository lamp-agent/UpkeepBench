# 维护分数能预测交付后还会出什么问题吗？

[English](VALIDATION.md) · [案例收集](INTAKE.zh-CN.md) · [配对估计](ANALYSIS.zh-CN.md)

助手把第一份发票归对了，留下的默认设置仍可能出错。这个工具比较两份风险预测。一份只使用首单表现，另一份使用完整的维护评测结果。两份预测都要在回访前确定。后续结果由获准查看记录的人另行评定。

## 如何组织一次回访

真实回访由材料保管人在**公开仓库外的受控目录**中完成。按[复现指南](REPRODUCTION.zh-CN.md)安装冻结版本的 wheel，以下 `python` 使用该虚拟环境的解释器。预测、原始结果、开启文件都留在这个目录。每批事件共用一个预测截止日和一个回访窗口。先熟悉流程可用[公开交接演练](RELEASE.zh-CN.md)，无需任何私人数据。

1. 保管人核实授权，去除身份信息，为每个事件和来源组指定稳定的代号。相关事件提前归入同一组。同一事件的重试或多次上报只留一条。
2. 冻结回访对象、分数到概率的换算方式，以及每个结果的固定基线预测。观察后续结果前，将公开收据交给独立保管人留存。本地日期和摘要无法证明实际交接时间。回访对象可以与盲测对象不同。负责人需分别核对回访与开发、校准、盲测材料在事件和来源组上有多少重合。
3. 窗口结束后，由不看预测的人判定结果。在本地运行 `evaluate` 和 `verify`。原始文件和开启承诺所需的随机数由保管人留存。
4. 对外分享前，先审查小组汇总是否可能暴露个人信息。接收方仅凭原先保存的收据和汇总文件就能运行 `check`。

```sh
python -I -m upkeepbench.validation freeze predictions.json --receipt forecast.json --opening opening.json
python -I -m upkeepbench.validation evaluate predictions.json outcomes.json --receipt forecast.json --opening opening.json --out followup.json
python -I -m upkeepbench.validation verify predictions.json outcomes.json followup.json --receipt forecast.json --opening opening.json
python -I -m upkeepbench.validation check followup.json --receipt forecast.json
```

生成收据和汇总时只会新建文件。`opening.json` 保存私密随机数。公开文件仅含汇总计数、分数和摘要等研究信息。命令行仅打印简要收据。经授权和披露审查后，只有 `forecast.json` 和 `followup.json` 供整理审阅材料时使用。

## 输入约定

文件结构见下方的纯构造验算。提前写明如何用两项指标预测风险。如果直接将“通过”转换为二元故障预测，应反转方向。两份预测、换算规则和基线都只能用截止日前已经获得的信息。

| 字段 | 含义 |
| --- | --- |
| `kind` | 方法验算填 `constructed`。`followup` 表示在本地声明已获回访授权。两份输入必须一致。 |
| `benchmark_version` | 必须等于安装的 `upkeepbench.__version__`。复核时使用同一版本。 |
| `protocol_id` | 使用 `upkeepbench.release.current_protocol()`。预测文件、冻结收据、公开汇总都要与安装的评测协议一致，即使版本号没变也会核对。 |
| `cohort_sha256` | 已留存的[案例收集承诺](INTAKE.zh-CN.md)中的 `sha256`，或单独冻结的回访清单摘要。由审阅人核对入选案例、事件和根组的对应关系。 |
| `rules_sha256` | 冻结方案的摘要，涵盖预测器版本、校准方法、基线、排除条件、标签定义和分组依据。 |
| `permission_sha256` 和 `evidence_sha256` | 回访时分别引用本地授权记录和已审阅的结果证据。摘要使用 64 位小写十六进制字符串。原件留在本地。 |
| `independence_review_sha256` | 事前抽样与独立性审查的摘要。没有该项材料时填 `null`。纯构造用例的三个证据引用都填 `null`。 |
| `cutoff`、`horizon_days`、`as_of` | 统一使用 UTC 日期。使用截至预测日的信息。观察从次日起的指定天数。审阅日期不得早于窗口最后一天。本地核验 `followup` 时拒绝晚于当前 UTC 日期的审阅记录。纯构造验算可使用模拟日期。 |
| `event`、`root` | 事件代号和来源组代号。长度为 1 到 64，以小写字母或数字开头，可包含下划线和连字符。任一文件中事件重复，或回访文件出现计划外事件，均会拒绝。 |
| `first` 和 `full` | 分别是首单和完整维护评测给出的四个风险概率，取值为 0 到 1。整份预测缺失填 `null`。固定基线 `baseline` 必须含全部四个概率。任一问题发生的概率不能低于最高单项概率，也不能超过三项概率之和。 |

`recurrence` 表示同一故障再次出现。`rollback` 表示因该故障撤回已交付的改动。`rework` 表示需要额外修正这项改动。预先安排的测试和无关新需求不计入。同一事件可能同时命中多项。任一项为真时，主结果 `any` 为真，三项全为假时才为假，其余情况未知。

| 回访状态 | 三项标签如何填写 |
| --- | --- |
| `complete` | 三项均为布尔值。给出否定结论需要观察至窗口结束。 |
| `partial` | 至少一项已知，至少一项为 `null`。每个否定结论仍需该项观察完整。 |
| `lost` | 途中失访。保留已观察到的阳性，其余项填 `null`。 |
| `unknown` | 三项均为 `null`。完全缺少回访记录的事件另记为 `unreported`。 |

## 怎样判断哪份预测更好

每个结果分别统计首单和完整维护预测能够覆盖多少已知标签，见 `known_first` 和 `known_full`。仅当两份预测和标签都存在时，该事件才进入三项评分。先计算预测概率与实际结果之间的平方误差，再在各根组内取平均，最后对各根组等权平均。`delta` 等于首单 Brier 损失减去完整维护 Brier 损失。正值有利于完整评测。还要看 `baseline_brier`，两份预测都可能输给固定基线。

`bounds` 给出**有两份预测的全部事件**中，差值可能达到的上下界。每个未知结果分别尝试 0 和 1，两份预测使用同一个假设结果。即使某个根组全部失访，也保留在这项计算中。缺少预测的事件不进入区间，需另行检查遗漏了哪些人群。没有可比观察时，三项损失和差值都留空。

如果整个根组失访，已知记录算出的 `delta` 可能落在 `bounds` 之外。已知记录不含这个根组，计算上下界时会恢复它的权重，再尝试不同的未知结果。

复发、回滚和返工三个分项只报告描述量。只有 `any` 配对完整、同时出现正负结果、根组差异有变化且事先登记独立性审查时，才考虑给出统计区间。沿用[配对分析](ANALYSIS.zh-CN.md)的报告约定，不足 20 个根组时也不提供区间。达到这个数量不能保证估计精确，该约定也不设外部验收配额。95% 百分位区间按根组重采样 5,000 次，随机种子为 2200。

## 公开核对和本地复算

只有一个已知事件时，可以从 Brier 损失反推出预测概率，精度受取整影响。阴性时取损失的平方根，阳性时用 1 减去这个平方根。首单预测和完整维护预测各自都要满足同一条件。`any` 的风险至少与最高单项风险一样大，且不能超过各项之和。例如，回滚的概率为 1，发生任一问题的概率就不可能是 0。即使标签缺失，`bounds` 的宽度和中点也可能透露两份预测之间的关系。分享小样本汇总前需考虑这些信息能否公开。

多个事件的核对使用平均损失和平均风险的上下界，同时考虑缺失标签对根组权重的影响。两个端点即使各有一条观察，也可能对应不同事件，不能只看条数就逐项比较。

`check_summary(report, receipt=receipt)` 核对公开文件的结构、摘要、版本、协议、覆盖情况、复合标签和分数约束。JSON 保留原精度，只在展示时取整。假设两个根组共三个事件，只有一个阳性。阳性落在双事件组时，等根权重下的阳性率是 0.25，落在单事件组时则是 0.5。根组大小也限制了区间端点的可能范围。百分位区间可以不含点估计。

公开核对只检查必要条件，无法还原实际组大小和每次重采样。回访收据为授权及已登记的独立性审查保存加盐摘要，报告为结果证据保存加盐摘要。纯构造用例的这些字段都留空。日期与证据引用保留在本地。`verify(plan, outcomes, receipt=receipt, nonce=nonce, report=report)` 在本地核对承诺并从输入重算。发送方也能自行重算摘要。负责人仍须核查授权、事前留存、抽样方式、事件去重、独立性、标签质量及适用人群。所有报告都保留 `review_required=true`。

## 纯构造验算

一组有两个阳性事件，另一组只有一个阴性事件。若逐事件等权，完整评测会显示三分之一的优势。按根组等权，两种预测打平，且都输给固定基线。

```python
from secrets import token_hex
from upkeepbench import __version__, validation as v
from upkeepbench.release import current_protocol

def risk(p):
    return dict.fromkeys(("any", "recurrence", "rollback", "rework"), p)

# Constructed arithmetic exercise only. No field records or files.
plan = {
    "schema": v.PLAN, "kind": "constructed", "benchmark_version": __version__,
    "protocol_id": current_protocol(),
    "cohort_sha256": "a" * 64, "rules_sha256": "b" * 64,
    "permission_sha256": None, "independence_review_sha256": None,
    "cutoff": "2026-01-01", "horizon_days": 7, "baseline": risk(0.5),
    "predictions": [
        {"event": e, "root": r, "first": risk(0), "full": risk(1)}
        for e, r in [("a", "x"), ("b", "x"), ("c", "y")]
    ],
}
nonce = token_hex(32)
receipt = v.freeze(plan, nonce=nonce)
outcomes = {
    "schema": v.OUTCOMES, "kind": "constructed", "freeze_sha256": receipt["sha256"],
    "as_of": "2026-01-08", "evidence_sha256": None,
    "observations": [
        {"event": e, "status": "complete", "recurrence": e != "c",
         "rollback": False, "rework": False} for e in ("a", "b", "c")
    ],
}
report = v.evaluate(plan, outcomes, receipt=receipt, nonce=nonce)
row = v.check_summary(report, receipt=receipt)["endpoints"]["any"]
assert (row["paired_roots"], row["paired"], row["delta"]) == (2, 3, 0)
assert row["first_brier"] == row["full_brier"] == 0.5
assert row["baseline_brier"] == 0.25
assert row["inference"]["interval"] is None
```
