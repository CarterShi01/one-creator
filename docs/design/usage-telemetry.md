---
doc: design
title: "用量遥测 — 交易从业务真相联邦读、资源遥测落 Storage ledger"
status: current
summary: "Role 使用是派卡交易,从 Execution 联邦读;资源使用是遥测,用中性事件信封落 Storage ledger.usage;两者只统一读面,不复制真相。"
canon: usage-telemetry
adrs: ["0113", "0112", "0110", "0059", "0053", "0051", "0056"]
last_reconciled: "2026-08-11"
---

# 用量遥测

## 1. 一句话

资源使用通过各手/网关/Provider 的原生遥测汇入一个 metadata-only 事件信封;
role 使用则直接从派卡事实派生。两者统一在 `api.usage.of`,不统一存储。

## 2. 两个事件族

信封是 `{ts, kind, name, hand, outcome, count}`,不记 args、prompt、卡内容或凭证。

- 资源用量:`skill` / `mcp`;
- 学习漏斗:`learn_deposit` / `reflect_run` / `skill_candidate` / `skill_promoted`。

事件账本住 Storage `ledger.usage`,由 durable Git 备份。调用方必须经
`team/materialize/state/oc_paths.py`/Storage Catalog 寻址,不拼旧 `hermes-home/projects/...` 路径。

## 3. 交易面与遥测面

| 类型 | authority | 是否进 ledger |
|---|---|---|
| role 派卡 | Execution:Backlog Card assignee/status | 否,从 `kanban_tools` 兼容门面联邦读 |
| Card Run | `work.runtime-db` 的 lease/run event | 否,从 Execution 投影读 |
| skill | 各手/Provider 原生 usage | 是,采集 delta |
| MCP leaf | Gateway Prometheus/OTel | 是,采集 delta |

`kanban_tools` 是兼容模块名,它的当前后端是 Backlog + `oc.db`,不是 `kanban.db`。

## 4. 合流点探头

| 合流点 | 原生账 | adapter |
|---|---|---|
| Hermes Provider | provider profiles 下 `.usage.json` | `hermes_usage_scrape.py` |
| Claude Code / Codex | 手原生遥测 | OTel/pull adapter |
| agentgateway | Prometheus request counters | `gateway_scrape.py` |
| Execution | Backlog Card + `oc.db` run | 直接联邦读,不采集第二份 |

新增一只手只需增加它的 adapter,事件信封与读面不变。

## 5. 休眠修剪

`checkup.prune_report` 可用 role 派卡数与资源激活数产生建议,但不自动合并/降级角色。
建议经 `team.operations` 进 HITL 通道。Doctor 检查采集任务是否在跑,不用 ledger mtime
判故障——“没有使用”与“采集断了”必须分开。

## 关键不变量

- role 事件永不进 usage ledger;派卡事实只保留一份。
- 账本只记 metadata,绝不记业务内容或 secret。
- 探头借原生账,不在每个资源上埋一套定制计量。
- 修剪只举手,不自动执行。
- Storage 拥有物理 custody,Usage 域拥有信封与聚合语义。
