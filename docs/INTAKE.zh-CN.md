# 收集案例，检查哪些题必须放在同一组

[UpkeepBench](../README.zh-CN.md) · [English](INTAKE.md) · [示例清单](../examples/contributions/manifest.json) · [贡献指南](../CONTRIBUTING.md)

公开的发票归档题和新投稿的提醒题可能来自同一次历史压缩变更。另一道题又可能把两个项目通过同一个工作流连起来。划分前要沿着这些关系一直查下去，避免调试过的案例换个名字就进入留出组。

工具核对本地声明、材料文件和分组结果。**候选**只表示通过了这些检查。材料授权、接触历史、保管方独立性和后续外部复现仍需分别核实。

## 先跑公开样例

在仓库根目录使用 Python 3.10 及以上版本。无需联网、下载模型或安装其他依赖。每次输出请使用新文件名。

```sh
python -m upkeepbench.intake check examples/contributions/manifest.json --materials examples/contributions/materials --local-plan runs/intake/plan.json
python -m upkeepbench.intake commit examples/contributions/manifest.json --materials examples/contributions/materials --out runs/intake/public.json --opening runs/intake/opening.json
python -m upkeepbench.intake verify examples/contributions/manifest.json --materials examples/contributions/materials --receipt runs/intake/public.json --opening runs/intake/opening.json
```

样例来自 `e2efbb9c15a0` 版本的[公开合成案例](../upkeepbench/memory/clarify/cases.json)，每项服务一个文件。它们共用项目、历史压缩变更、作者和来源，都已用于开发。结果应为 **2 个开发案例、1 个关联组、0 个候选**，没有外部审阅记录。给以上任意命令加上 `--require-candidates`，这份纯开发清单就会被拒绝。

`check` 输出数据概况，包括来源、许可范围、脱敏状态、公开和调试情况、审阅记录数及各类冲突涉及的组数。`--local-plan` 会另存每组的成员和阻挡原因，限保管方内部查看。`commit` 只在本地生成两个文件，不执行 Git 操作，也不会上传。

| 文件 | 由谁保管、用来做什么 |
|---|---|
| 清单、材料和本地分组表 | 由保管方放在公开仓库以外、限制访问的位置。授权文件、审阅意见和代号对照表也需妥善保管 |
| `--opening` 生成的文件 | 保管方与获授权的独立执行者持有。里面的随机值用于重新计算承诺，须和公开摘要分开 |
| `commit` 的 `--out` 文件 | 可供公开的汇总承诺，仅含格式版本、每种划分的组数与案例数，以及一个摘要值。发布前还需判断这些汇总数量是否适合公开 |

## 准备清单

用文本编辑器复制[示例](../examples/contributions/manifest.json)到保管方的工作目录。把已有开发记录和新候选放在同一份清单里，提前补齐项目别名和历史关联。清单中只写代号，不写真实姓名、联系方式、原始文件路径或用户原文。

顶层 `schema` 使用 `upkeepbench.intake/1`，`cases` 是非空数组。代号长度为 1 至 64 个字符，可以包含小写英文字母、数字、点号和连字符，开头必须是字母或数字。一个代号始终指向同一方或同一份记录。项目和团队改名后沿用原代号。

| 每个案例的字段 | 如何填写 |
|---|---|
| `id`、`material_sha256` | 唯一案例代号和已审材料原始字节的 SHA-256 小写摘要。运行 `python -m upkeepbench.intake fingerprint examples/contributions/materials/invoices.json` 可查看格式 |
| `origin`、`source`、`revision` | 来源类型可选合成 `synthetic`、改编 `adapted` 或投稿 `contributed`。另外填写来源代号与版本，同一来源跨版本沿用代号 |
| `project`、`workflow`、`change` | 上游项目、日常工作流和变更类别。相关变体共用同一代号 |
| `owner`、`author_team` | 来源所属方和出题团队。同一组织担任不同角色时也用相同代号 |
| `permission` | `scope` 可选允许分发 `redistribute`、仅供评测 `evaluation`。`record` 指向保管方保存的授权依据。公开材料需要分发许可 |
| `redaction` | `status` 填 `reviewed`，`record` 指向脱敏复核记录。只有合成案例可以填 `synthetic` 并注明生成依据 |
| `intent`、`public`、`debugged` | 选择开发 `development` 或候选 `candidate`。后两项按全部历史填写布尔值，缺失或 `null` 表示未知。用过这题做试跑或调优也算调试 |
| `reviews` | 针对当前材料版本的审阅记录数组，省略时按零份处理 |

材料目录中每个案例只放一个 `<id>.json` 普通文件，不放其他文件。工具只核对文件字节，不运行材料中的程序。换行或空格改变也要重新计算摘要。需要另行审查内容、预期行为及其判分依据。

每条审阅记录包含审阅人 `reviewer`、所属团队 `team`、唯一的意见记录代号 `record`、决定 `decision` 和已审版本的 `material_sha256`。一个人可以审不同案例，每次使用独立的记录代号，所属团队保持一致。二审需换一位来自另一团队的审阅人。提交版本只接受 `accept`。保管方另存历次异议和旧版本。当前版本带有未通过的决定，或审阅摘要已经过期，都会停止收集。

顶层可选 `links` 数组，例如 `[["invoices", "reminders"]]`。同一模板、同一上游变更等关系若没有体现在普通字段中，可在这里显式关联。引用不存在的案例、重复连线或自己连自己都会报错。

## 怎样核对候选

有候选时，在顶层填写 `custody` 对象。`entrants` 是参评团队代号数组。`custodian` 和 `executor` 分别指向保管团队和独立执行团队，两者应当不同。`mandate` 和 `development_inventory` 分别指向委任记录和已经核对过的开发题登记表。保管方另存原始依据。

1. 同项目、同工作流、同变更、同来源、材料摘要相同或贡献方相同的案例会归到一起。一个案例的所属方也可以是另一题的出题团队。再加上显式连线，沿整条关系链分组。调整案例、审阅、连线或参评团队的顺序不会改变结果。
2. 纯开发组留在开发集。候选与开发题有关、曾公开或调试过、接触历史未知，都会让整个关联组进入 `blocked`。缺少保管信息或没有开发题记录，也会阻挡候选。
3. 候选至少需要两个审阅团队，均独立于贡献方、参评方、保管方和执行方。候选所属方及出题方不能参评。保管方和执行方均不能是参评方或贡献方。
4. 有任何一组被阻挡时，整份清单都不能生成承诺。请核对本地分组表和原始依据，已经接触过的材料留在开发集。真正核对候选时全程加上 `--require-candidates`。

退出码 `0` 表示本地检查完成。`1` 表示存在被阻挡的组、要求候选却没有候选，或重新计算的承诺与存档不符。`2` 表示输入结构不合法、授权记录不足、材料过期或文件读写失败。

## 在私有目录核对获授权的候选材料

先按[复现指南](REPRODUCTION.zh-CN.md)安装指定版本的 wheel。保管方在公开仓库之外的受控目录中准备 `manifest.json`、`materials/` 和两个空目录 `local/`、`retained/`。使用虚拟环境的解释器，顺序执行以下命令。先看 `local/groups.json`，确认没有需要处理的关联组，再运行第二条。

```sh
python -I -m upkeepbench.intake check manifest.json --materials materials --require-candidates --local-plan local/groups.json
python -I -m upkeepbench.intake commit manifest.json --materials materials --require-candidates --out retained/intake.json --opening local/opening.json
python -I -m upkeepbench.intake verify manifest.json --materials materials --require-candidates --receipt retained/intake.json --opening local/opening.json
```

[盲测计划](BLIND.zh-CN.md)沿用这些文件名。只将已获准用于审阅的 `retained/intake.json` 复制为证据目录里的 `inventory.json`。

## 交给独立执行者

运行前，保管方核实原始依据和历史清单是否完整，离线保管开封文件，提前把公开承诺交给独立一方留存。执行者从该处取得原始承诺，分别在评测前后对同一份冻结清单运行 `verify`。它会重新核对材料、计算分组，再比较完整的承诺文件。清单中的无序列表会被排序，缺省项按上面的约定处理。材料文件逐字节核对。重新运行 `commit` 会生成新的 32 字节随机值，因此得到不同的摘要。

承诺相符说明当前材料与留存清单一致。遗漏历史题、隐瞒团队别名、声明失实或同时替换原始承诺和清单，都需要其他证据才能识别。实际执行后还要另存一份复现报告，记录冻结协议、被测版本、预算、覆盖范围、失败案例和独立计算的结果。留出题使用期间不要公开逐题记录和开封文件。
