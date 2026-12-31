# 总体正确率没变，两个服务各发生了什么？

[UpkeepBench](../README.zh-CN.md) · [English](ANALYSIS.md) · [措辞与存档对照](VARIATION.zh-CN.md) · [Python 实现](../upkeepbench/analysis/paired.py)

请求人始终用改写版，只改同事的两条消息。在 Granite 的 **72 对**记录中，请求人的存档有 **8 对**发生了变化。发票归档少答对 3 批，任务提醒多答对 3 批，各有 36 批。合起来看，正确率恰好没有变化。单独留下任何一个服务，结论都会变。

## 离线复算

在仓库根目录使用 Python 3.10 及以上版本。以下命令只用标准库和已记录的决策。每次导出请用新文件名。

```sh
python -m upkeepbench.analysis cross
python -m upkeepbench.analysis variation --out runs/variation.md
python -m upkeepbench.analysis cross --out runs/cross.json
```

也可以读取实验原有的完整 CSV。程序先复核公开记录，再逐项核对 CSV 后计算结果。允许调换行和列的顺序，缺失、重复或改动记录会报错。双人改写中比较两次原话所需的早期记录保存在仓库里，复算时需要保留这些文件。

```sh
python -m upkeepbench.memory.variation check --csv runs/pairs.csv
python -m upkeepbench.analysis variation --csv runs/pairs.csv --format json
python -m upkeepbench.memory.variation check --speakers --csv runs/speakers.csv
python -m upkeepbench.analysis cross --csv runs/speakers.csv --out runs/speakers.md
```

| 命令 | 每一对比较什么 | 如何处理分支和重跑 |
|---|---|---|
| `variation` | 两人都改写。比较能否以最少的提问和等待通过，无法确定时应立即暂缓 | 每个助手、每个存储版本各有 72 个起点，每个起点有三种补发安排。另查原话重跑和早期记录是否一致 |
| `cross` | 只改写一人。比较另一人最终的设置是否正确 | 每个改写方向、每种固定措辞各有 72 对。第一轮计入主结果。第二轮复查四种组合共 288 个输入 |

差值用改写后的正确率减去原话的正确率。Markdown 用百分点，JSON 用比例。一个错误值换成另一个错误值也算存档发生变化，正确率却不变。新增和避免误写只看另一人起初设置正确的 **24 批**。暂缓也能保住正确设置，所以要一起看是否放行。

两项实验共用服务、模板和起始记录。两份 CSV 分别有 2,160 行和 2,304 行。多个分支、助手和重跑会反复使用同一个起点，72 个起点也来自同一套设计。两个公开报告都只描述这些案例，不计算置信区间。每列服务结果也表示去掉另一项服务后会得到什么结果。

## 接入新的配对实验

每次调用只分析一个指标和一种对照。提前确定要纳入的案例，以及怎样记录缺失、无效或未执行的决策。调用方需核对原计划的案例清单。函数会检查每行是否有左右两个布尔结果，整对遗漏需要和清单比对才能发现。

```python
from upkeepbench.analysis import Pair, analyze

rows = [
    Pair(root="site-a", workflow="filing", start="job-1", left=True, right=False),
    Pair(root="site-a", workflow="filing", start="job-1", left=True, right=False, repeat="second"),
    Pair(root="site-b", workflow="filing", start="job-2", left=False, right=True),
]
result = analyze(rows)
assert result["groups"]["roots"] == 2
assert result["delta"] == 0
assert result["inference"]["interval"] is None
```

用 `root` 标记可能引入共同影响的最高层级，例如同一项目或作者。多个来源交叉时，把彼此关联的案例并入一组，或者先缩小分析范围。一个来源下可有多个工作流 `workflow`。同一起点共用 `start`，不同后续安排用 `branch`，同一安排的配对重跑用 `repeat`，后二者默认是 `main` 和 `first`。标识均为可打印的非空字符串，五项组合必须唯一。请选择能公开展示的名称。

先在每条分支内平均重跑结果，再按起点、工作流、来源逐层平均。同一层里，每个上级把自己的权重平均分给下一级。重跑可能改变某条分支的估计，但不会增加这条分支的总权重。若要反映实际业务频率，需要另外定义权重。

- `groups` 给出各层数量。`observed` 统计都通过、仅左通过、仅右通过和都没通过的底层次数，包括重跑。`weights` 是逐层平均后的四种比例。`delta` 为仅右通过的比例减去仅左通过的比例。
- `repeats` 按分支统计两侧的结果是否变化。`reversed` 表示重跑中既出现过仅左通过，又出现过仅右通过的分支数。分母是实际重跑的分支数 `replicated_branches`。
- `root_deltas` 和 `direction` 显示各组变化的方向。`pooled_reversal` 表示直接按行平均会不会得到相反方向。`leave_one_out` 每次去掉一个来源，分别统计方向反转和差值归零。只有一个来源时，此项为空。

## 何时给出区间

默认只给出描述结果。只有来源之间独立、可以相互替换且抽样设计支持这样的比较时，才把设计依据写入 `independence` 参数。这段文字会随报告保存。函数无法凭案例名或声明验证独立性。无法确认时请保持默认设置。

项目约定，少于 **20 个来源**或各组差值完全相同时不报告区间。达到这一数量也无法保证区间可靠。满足条件后，每次按原有来源数有放回地抽取整组数据，左右两侧和全部下级分支一起保留。共抽取 5,000 次，默认 `seed=2200`，以各次平均差值的 2.5% 和 97.5% 分位数作 95% 区间，分位数采用线性插值。

该区间只描述一个对照在所声明来源间的抽样变化。无法消除选择性报告、同时比较多项指标或来源相关造成的影响。请同时查看各组方向和逐组去除后的结果。报告不提供排名。
