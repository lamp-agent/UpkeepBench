# Hermes 重启后还记得下一次任务吗？

[中文首页](../README.zh-CN.md) · [English](HERMES-CHECK.md) · [历史故障](INCIDENTS.zh-CN.md) · [原始观测](../studies/fieldchecks/hermes/observations.json) · [源码清单](../studies/fieldchecks/hermes/manifest.json)

假设一份工作日简报已成功发送，但负责计算下一次时间的 `croniter` 包缺失。若把这份任务标记为“已完成”，以后的简报就会悄悄停掉。在 [Hermes 77547537](https://github.com/NousResearch/hermes-agent/commit/77547537b604293eceae8d81e5a6a216e1b51ee6) 上记录这次成功后，另开一个进程，用 Hermes 重新读取同一份 `jobs.json`。

| 输入 | 重启后状态 | 仍启用 | 下一次时间 |
|---|---|---|---|
| 每个工作日的简报，缺少 `croniter` | `error`，错误信息指向缺失的包 | 是 | 暂时无法计算 |
| 只发送一次 | `completed` | 否 | 无 |
| 每隔 45 分钟发送 | `scheduled` | 是 | 恰好在本次记录时间后 45 分钟 |

三组的 `last_status` 都是 `ok`，完成计数各增加一次，另一项暂停的库存任务完整保留。简报保持启用，排期仍然需要修复。这里直接向 [`mark_job_run`](https://github.com/NousResearch/hermes-agent/blob/77547537b604293eceae8d81e5a6a216e1b51ee6/cron/jobs.py#L2503) 提交合成的成功记录，没有启动调度循环或向外发送消息。

## 为什么上一次没有结果

[原始快照](../studies/incidents-v0.12/snapshot.json)缺少这个版本所需的模块。补齐定时任务的依赖后，仍然要调用 [`hermes_cli.config` 中的两个函数](https://github.com/NousResearch/hermes-agent/blob/77547537b604293eceae8d81e5a6a216e1b51ee6/hermes_cli/config.py#L468)。保留其余依赖，只移除这个模块，工作日简报会在首次写入 `jobs.json` 之前失败。原始记录保持不变，本次补上三个输入的后续观测。

[运行程序](../upkeepbench/fieldchecks/hermes/runner.py)逐字取出 `_secure_dir` 和 `_secure_file` 两个函数，并从同一提交引入它们调用的辅助函数。这样能实际调用 [Hermes 的文件存储](https://github.com/NousResearch/hermes-agent/blob/77547537b604293eceae8d81e5a6a216e1b51ee6/cron/jobs.py#L583)，无需启动交互配置界面。临时目录设置 `HERMES_SKIP_CHMOD=1`，不评测权限变更。原版 [三个输入](../upkeepbench/incidents/cases/hermes-cron.json)和[记录步骤](../upkeepbench/incidents/probes/hermes-cron.py)保持不变。

## 技能更新中断后会发生什么

[技能同步](https://github.com/NousResearch/hermes-agent/blob/77547537b604293eceae8d81e5a6a216e1b51ee6/tools/skills_sync.py#L500)沿用五个已验证的输入，把初次同步、恢复和再次同步分别放进三个进程。每次都查看实际保存的 `SKILL.md` 和 `.bundled_manifest`。

| 本地情况 | 重启后的处理 |
|---|---|
| [原文件只剩备份](../upkeepbench/incidents/cases/hermes-backup.json) | 恢复原件并升级笔记技能 |
| 备份里有用户的修改 | 保留用户写下的页边批注要求 |
| 用户主动删除，未留备份 | 保持删除 |
| [同名本地技能内容不同](../upkeepbench/incidents/cases/hermes-collision.json) | 保留本地技能，内置清单不接管它 |
| 同名且内容一致 | 纳入内置清单并接受升级 |

每个场景中的另一个技能都正常升级。第三次启动后再次同步，五组文件和清单均保持稳定。这五组复用已有输入，增加的是重启检查。

## 自行核对

在仓库根目录用 Python 3.10 及以上版本运行离线检查。它核对原始输入、上游版本、存储内容和重启后的读数，无需第三方包。

```sh
python -m upkeepbench.fieldchecks.hermes check
```

如需执行锁定版本的上游代码，请使用 Python 3.12。`fetch` 从 GitHub 获取 36 份指定源码并逐份校验，后续命令只读缓存。每次导出使用新文件名。

```sh
python -m upkeepbench.fieldchecks.hermes fetch
python -m upkeepbench.fieldchecks.hermes rerun --out runs/hermes.json
python -m upkeepbench.fieldchecks.hermes inspect runs/hermes.json
python -m upkeepbench.fieldchecks.hermes rerun --reverse --out runs/hermes-reversed.json
```

正序和逆序各运行一次，八个输入的判定结果相同。执行时间戳会变，检查的是两次记录的时间差。每组使用独立的临时主目录和 UTC 时区。新进程禁用第三方包，并拦截 Python 的网络和子进程调用。YAML 和可选技能来源登记只提供空的导入入口。范围限于已核对的 Hermes 组件，未使用模型、用户档案或生产服务。
