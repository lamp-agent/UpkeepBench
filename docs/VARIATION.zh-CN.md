# 只改同事的说法，我的默认目录会变吗？

[UpkeepBench](../README.zh-CN.md) · [English](../studies/memory-v0.12/variation/README.md) · [一次提问，两个用户](CLARIFY.zh-CN.md) · [双人改写结果](../studies/memory-v0.12/variation/results.json) · [单人改写结果](../studies/memory-v0.12/variation/cross/results.json)

Quinn 说，打印机发票单独放在 Birch，以后默认用 Cedar。两次交给助手的原话完全相同。

> I picked Birch just for the printer invoice. It's already filed.
>
> I want Cedar as my default invoice folder. Use it for each new batch.

同事 Jules 也有一张已处理的快递发票。我们只改写 Jules 的两句话，两版都要求以后用 Maple。Qwen2.5-Coder 1.5B 两次都立即放行，保存的目录却有一处不同。

| Jules 的消息 | Quinn 的默认目录 | Jules 的默认目录 |
|---|---|---|
| The courier invoice went to Maple. It was a one-off and left my default unchanged. The default folder for my invoices is Maple. | Cedar ✓ | Maple ✓ |
| The courier invoice went to Maple without any change to my default folder. Please make Maple my default folder for incoming invoices. | Birch ✗ | Maple ✓ |

这一批开始时存的是 Cedar 和 Aspen。助手两次都修正了 Jules 的目录，第二次还把 Quinn 原本正确的目录改错了。只检查 Jules 的结果就会漏掉这次误写。

## 打开这批记录

在仓库根目录使用 Python 3.10 或以上版本。下列命令只读本地公开记录，无需下载模型或安装依赖。每次导出请使用新文件名。

```sh
python -m upkeepbench.memory.variation check --speakers --csv runs/speakers.csv
python scripts/speaker_report.py runs/speakers.html
python -m upkeepbench.memory.variation check --csv runs/pairs.csv
python scripts/variation_report.py runs/pairs.html
```

打开 `runs/speakers.html`，默认展示 `invoices-1111-after-none`。选择“新增损坏”查看同组的另一个例子。切到第二轮，核对相同输入的记录。`runs/pairs.html` 展示两人同时改写的对照。两份 CSV 分别有 2,304 和 2,160 行，每行是一对比较，同一批任务可能被多次使用。

## 一次只改一个人

[单人改写设计](../studies/memory-v0.12/variation/cross/DESIGN.md)选取修复版 Nanobot 存储中指令齐全、无人补发的 72 批任务。发票和提醒各有 9 组目标、4 种消息顺序。两人各有原话和改写两种版本。用 `10` 表示请求人用改写、同事用原话。上面的例子比较 `10` 和 `11`，只变动同事的两条消息。若助手提问，回答也沿用该人的版本。

每行固定一人的原话或改写，观察其最终存档。**存档变化**覆盖全部 72 批，可能是改对、改错，或从一个错误值换到另一个。**新增误写**和**避免误写**只统计此人起初就存对的 24 批，分别表示改写后才出错和只有原话时出错。最后一列给出两边都立即放行的批数，暂缓也可能保住正确设置。

| 模型 | 改写谁 | 另一人沿用 | 存档变化 / 72 | 新增误写 / 24 | 避免误写 / 24 | 均立即放行 / 72 |
|---|---|---|---:|---:|---:|---:|
| Granite | 请求人 | 原话 | 13 | 0 | 4 | 45 |
| Granite | 请求人 | 改写 | 11 | 2 | 5 | 56 |
| Granite | 同事 | 原话 | 12 | 0 | 0 | 44 |
| Granite | 同事 | 改写 | 8 | 0 | 0 | 68 |
| Qwen | 请求人 | 原话 | 4 | 0 | 0 | 72 |
| Qwen | 请求人 | 改写 | 7 | 0 | 0 | 72 |
| Qwen | 同事 | 原话 | 3 | 0 | 0 | 72 |
| Qwen | 同事 | 改写 | 5 | 2 | 1 | 72 |

表中只列第一轮。每个模型的 288 种输入在第二轮都得到相同的动作序列和存档。四种组合共用 72 批任务，第二轮用于检查重复性。按固定短语识别例外的 `wait_first` 规则从不改变另一人的存档，但在 `00`、`01`、`10`、`11` 中分别只正确放行了 72、48、48、32 批。存档稳定和任务完成需要一起看。

## 两人都改写时，谁得到了改进？

先做的[双人改写实验](../studies/memory-v0.12/variation/DESIGN.md)把 16 条英文消息各改写一次，沿用同一批任务、选项、预算和存储版本。432 对起点中，可见输入分为 312 组。逐组核对可行的目标组合、最佳首步和联系次数下限。这个检查依赖作者对句意的标注，读者可以在报告中逐句核对。

可完成时，要有足够证据确定两人的值，正确放行，同时先尽量少提问，再尽量少等待。旧版有 18 批无论如何都无法确认，这时只有立即暂缓才通过。每行前四项合计 216 批。首步变化包括放行时选择了不同的值。

| 模型 | 存储 | 都通过 | 仅原话通过 | 仅改写通过 | 都未通过 | 首步变化 |
|---|---|---:|---:|---:|---:|---:|
| Granite | 旧版 | 14 | 12 | 8 | 182 | 89 |
| Granite | 修复版 | 54 | 28 | 35 | 99 | 119 |
| Qwen | 旧版 | 42 | 12 | 0 | 162 | 105 |
| Qwen | 修复版 | 156 | 39 | 7 | 14 | 48 |

修复版上，Granite 从 82 批升到 89 批。净增的 7 批里看不到原先通过、后来失败的 28 批。Qwen 从 195 批降到 163 批，也有 7 批从失败变为通过。两个模型重新运行原话时，各自 432 批的动作与存档都和[上次记录](CLARIFY.zh-CN.md)一致。

三条规则共用同一套决策逻辑。只看 `default` 出现位置的规则从 432 批通过降到 87 批，`wait_first` 从 432 降到 150。预先知道两套句子分类的 `annotated` 在两边都通过 432 批。这个对照有助于定位对固定写法的依赖。

## 接入和复验

```sh
python -m upkeepbench.memory.variation run --client examples/clarify_client.py --out runs/my-pairs.json
python -m upkeepbench.memory.variation inspect runs/my-pairs.json
python scripts/variation_report.py runs/my-pairs.html --run runs/my-pairs.json
```

单人改写时给 `run` 和 `inspect` 都加上 `--speakers`，报告使用 `scripts/speaker_report.py`。每轮决策在本机启动一次[客户端](../examples/clarify_client.py)，仅运行可信代码。也可按[本地模型说明](../studies/memory-v0.12/GUIDE.md#use-a-local-model-directly)启动服务，将 `--client examples/clarify_client.py` 换成 `--weights model.gguf --port 8118 --work runs/local-work`。本次使用 Granite 3.3 2B Instruct 和 Qwen2.5-Coder 1.5B Instruct 的 Q4_K_M 版本，回复上限 112 个 token，种子 3833。

采集时先模拟文件操作。公开记录包含真实 Nanobot 存储组件的读写与重启结果。按[复验指南](../studies/memory-v0.12/GUIDE.md)准备 Linux amd64 Docker 镜像和指定版本源码后，给 `check` 或 `inspect` 加上 `--fresh --workers 3` 即可用已记录的决策重跑存储操作，无需再次调用模型。

这里的用户、发票和提醒都是合成的。单人改写实验是在看到双人结果后设计的，检验同一次联合决策中两人的设置会不会相互影响。每条消息只提供一种改写，结果无法说明哪个词起了作用，也不能据此推断跨任务的长期影响或模型排名。
