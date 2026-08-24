---
doc: report
title: ADR 0119 semantic inventory
status: done
owner: architect
workitem_ref: workitem://one-creator/wi_0119
report_kind: review
harvest: ["design: execution ownership is reflected in current domain canon"]
---

# ADR 0119 语义盘点与迁移看板

> 权威目标：`docs/adr/0119-runner-truth-execution-realign-acp-prefect-kanboard.md`。
> 状态只允许 `待迁移`、`双读`、`保留`、`退役`；完成门以
> `runner/tests/contract/test_tool_contract.py` 全绿为前提。

## 契约与边界

当前 `master` 已经把旧 `work_next/work_context/work_signal/work_alive/workitem_create/team_commit`
线收敛为 Contexture 地址。迁移冻结的是这些地址的实际生产等价面：

| 旧名 | 当前权威地址 | 终态 |
|---|---|---|
| `work_next` | `work-execution/next-work` | 保留签名与返回形状，内部改读 Prefect/Kanboard |
| `work_context` | `work-execution/card-context` | 保留 |
| `work_signal` | `complete-card` / `block-card` / `report-work` | 保留 |
| `work_alive` | `work-execution/check-run` | 保留 |
| `workitem_create` | `workitem/create-workitem` | 保留 |
| `team_commit` | `work-execution/commit-plan` | 保留 |
| `kanban_tools` | `infrastructure/cards.py` 18 函数 + `run.py` 20 函数 | 兼容签名冻结 |
| cockpit snapshot | `cockpit/backend/snapshot.py` | read-model 形状冻结 |

## WorkExecution

| 文件 | 现有职责 | ADR 分类 | 状态 | 终态承载 |
|---|---|---|---|---|
| `controllers/role.py` | Contexture 工具契约、授权、注意力队列 | 瘦身/保留 | 保留 | 冻结契约 + Prefect/Kanboard 调用边界 |
| `infrastructure/backlog.py` | Markdown Task 存储、CLI、归档/对账 | 退役 | 退役 | 2 行 Kanboard 兼容 import；Markdown/CLI 实现已删 |
| `infrastructure/cards.py` | 卡 18 函数兼容面 | 瘦身/保留 | 保留 | Kanboard adapter + 纯形状映射 |
| `infrastructure/graph.py` | DAG 写入、模板幂等、环检测 | 瘦身/保留 | 保留 | Kanboard task links + Python 环检测 |
| `infrastructure/lease.py` | claim/renew/fencing/TTL | 退役 | 退役 | 2 行兼容 import；Prefect flow UUID/claim lock |
| `infrastructure/events.py` | run event/outbox/signal | 退役 | 退役 | 2 行兼容 import；Prefect state + Kanboard comment 投影 |
| `infrastructure/run.py` | run 兼容面与卡状态桥 | 瘦身/保留 | 保留 | 冻结 20 函数兼容面，底层只调用 adapter |
| `infrastructure/mailbox.py` | Card 正文四边、HITL 投影 | 部分保留 | 保留 | Prefect input 权威；Kanboard comment/metadata 投影 |
| `infrastructure/routing.py` | OC Role/Hand placement 产品规则 | 保留 | 保留 | Python adapter |
| `models/pending.py` | ACP approval/input 形状翻译 | 保留 | 保留 | Python adapter |

## Runner

| 文件 | 现有职责 | ADR 分类 | 状态 | 终态承载 |
|---|---|---|---|---|
| `drivers/acp.py` | 唯一 ACP 会话循环与配置 lane | 保留 | 保留 | 通用 ACP driver |
| `drivers/gateway_acp.py` | Claude/Codex gateway 包装 | 退役为配置 | 退役 | ACP profile |
| `drivers/process_json.py` | `claude -p` / `codex exec` 特化协议 | 退役 | 退役 | 官方 ACP endpoint |
| `supervisor.py` | worker 线程/停机 | 退役 | 退役（文件删除） | Prefect deployment worker |
| `policy.py` | WorkItem 自动化筛选 | 迁至服务端产品规则 | 退役（文件删除） | `role.py` autonomy/placement + Prefect claim lock |
| `execution.py` | checkpoint/resume/terminal ack | 退役 | 退役（文件删除） | Prefect state/result/input |
| `hitl.py` | ACP 事件→pending 投影 | 瘦身后内联 | 退役（文件删除） | ACP driver ↔ Prefect input adapter |

## 已确认的设计修正

1. Kanboard `updateTask` 没有 compare-and-swap 参数，不能单独证明“并发认领无双领”。
   原子 claim/fencing 必须由 Prefect flow-run 状态负责，Kanboard assignee/column 是 Task 投影。
2. Prefect `pause_flow_run` 只会阻塞当前进程；要满足 worker 被杀后恢复，必须使用有 deployment、
   `persist_result=True` 的 `suspend_flow_run`，再由 worker 重调度。
3. 切换时旧 Card store 没有 Card/lease/run-event 数据，Kanboard 也是空的；
   因此 L3 无需搬卡。既有 WorkItem 记录原样保留，已消失的历史 board
   binding 投影为 unavailable，不伪造新卡。

## Gate 状态

| Gate | 判据 | 状态 |
|---|---|---|
| 0 | Contexture schema + 38 个 Kanban 兼容函数签名 + 空板/HITL 响应黄金样本全绿 | 完成 |
| 1 | 单一 ACP driver 跑通 Hermes | 完成：真实 canary `run_ab256d9c53bc4e6098e2a98b60707b0e` 返回 `ACP_GATE1_OK` |
| 2 | Prefect claim→run→suspend→worker restart→resume→signal | 完成：隔离 SQLite server 实际杀/启 worker，journal 无副作用重放 |
| 3 | run/HITL 权威迁 Prefect，旧机制退役 | 完成：生产 `card_flow` 实杀 worker，Paused→resume；Gateway start 仅 1 次 |
| 4 | Kanboard 卡/边/metadata/comment/并发 claim 竖切 | 完成：真容器真 Task，两并发仅一人认领 |
| 5 | read-model 对账归零并切写 | 完成：Cockpit board/pending 逐字段 diff=0；现网待迁 Card 集为空 |
| 6 | 旧码删除、adapter 行数与全量验收 | 完成：旧 Runner 四文件删除；`oc_adapter` 555 行；全套门禁见部署回执 |
