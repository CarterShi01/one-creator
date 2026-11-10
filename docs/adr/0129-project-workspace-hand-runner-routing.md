---
id: "0129"
title: "自动 Task 按 ProjectWorkspace 与 Hand 匹配 Automation Runner"
status: superseded
date: 2026-08-31
deciders: [founder]
tags: [project, team, task, automation, runner, omnigent]
decision: "Task 只冻结 Team Profile 与 Hand；ProjectWorkspace 唯一决定 Machine/workspace；Automation Runner 表达某 Machine 上已启用的 Hand→Omnigent Agent 能力；中心 Worker 仅按三者精确交集派发，不再让 Task、selector、Lane 或 Project Policy 选择机器。"
supersedes: ["0128"]
depends_on: ["0126"]
superseded_by: "0154"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

> 2026-11-10 由 [ADR 0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 取代：Omnigent 与 Prefect 已删除，自动 Task 由 Agent 经 MCP 持租约领取；OC 不运行自动化。

# ADR 0129 · ProjectWorkspace × Hand × Runner

## 1. 要解决的错误

`Task → Lane(agent + logical placement)` 把业务意图和运行资源绑在了一起。它允许创建者在 Task 上选择
机器，也要求 Project Policy、Lane 和部署环境重复维护位置。最严重的后果是：只要某个 Lane 在线，系统就
可能把 `one-creator` Task 派到并不存在 `one-creator` workspace 的机器。

Team selector 也不应承担运行路由。selector 适合查询 Profile 集合，不适合表达一条 Task 已经选择的
Profile，更不应间接决定物理机器。

## 2. 五个事实，五个 owner

| 事实 | Authority | 最小内容 |
|---|---|---|
| 谁来做、需要哪类执行器 | Kanboard Task | `assignee` Profile + `execution.hand` 快照 |
| Profile 对应什么 Hand | Team declarations | `Profile.hand` + compatible harnesses |
| Project 当前在哪里执行 | Project | 一个 `ProjectWorkspace(project, machine_ref, workspace)` |
| 哪台机器启用了什么自动能力 | Automation | `Runner(machine_ref, hand, agent_ref)` + 状态/并发 |
| Machine 对应哪个实时 Host | Hands | `RuntimeHostLink(machine_ref, provider_host_ref)` |

Omnigent 继续唯一拥有 Agent、Host、Harness、Session；Prefect 继续唯一拥有 Flow Run、retry、pause/resume。

## 3. 唯一派发公式

```text
Task.assignee
  └─ Team Profile ──hand──┐
                          ├─ exact match ─→ Automation Runner ─→ Omnigent Agent
ProjectWorkspace ─machine─┘                         │
        │                                           │
        └─ workspace              Machine ─HostLink─┘
```

一条新 Attempt 必须同时满足：

```text
task.execution.mode == automatic
task.execution.hand == team[task.assignee].hand
project_automation.enabled
runner.status == enabled
runner.hand == task.execution.hand
runner.machine_ref == project_workspace.machine_ref
host_link.machine_ref == project_workspace.machine_ref
runner.agent harness ∈ team hand compatible_harnesses
```

任一事实缺失、冲突或不可观测都 fail closed。系统不得回落到其他机器、其他 Hand、Task 上的 legacy Lane，
也不得用“任意在线 Agent”猜测。

## 4. 有意保持简单的约束

1. 一个 Project 同时只有一个当前可写 `ProjectWorkspace`。多台机器上的 clone 可以存在，但不会都成为自动
   执行位置。移动 Project 是一次显式 CAS 操作。
2. 同一 `Machine + Hand` 同时最多一个 enabled Runner。因而选择结果唯一，不需要优先级、权重、selector
   或负载均衡政策。
3. `ProjectAutomationPolicy` 只保留 `enabled` 和 `max_concurrency`。它不列 Runner，不选择默认 Runner。
4. Runner 不维护 `allowed_projects`。Project 是否能到达 Runner 已由唯一 ProjectWorkspace 的 Machine 精确
   决定；Project 级启停由 ProjectAutomationPolicy 决定。
5. Task 不保存 `runner_ref`、`agent_ref`、`machine_ref`、`host_ref` 或绝对路径。具体选择只在 Attempt 创建时
   成为不可变审计快照。

若未来确需一个 Project 多活、同 Machine+Hand 资源池或跨机器 fallback，必须以独立 ADR 增加；当前实现
不预埋半成品策略字段。

## 5. Task 与 `/do`

`/do` 选择 Team Profile。Work application 通过 Team 的窄接口解析 Profile，并原子写入：

```json
{
  "assignee": "dev-codex",
  "execution": {"mode": "automatic", "hand": "codex"}
}
```

调用者不独立提交 Hand；若底层兼容 API暂时接受它，也必须验证与 Profile 完全一致。Profile 变更不会静默
改写既有 Task 的 Hand 快照；显式重新分配 Task 时才重新解析并写入。

## 6. Runner 不是常驻 consumer

系统仍只有一个长期驻留的 `oc-work-automation` Prefect worker。`AutomationRunner` 是可管理的运行资源/
准入记录，回答“这台 Machine 上的这类 Hand 是否允许接新任务”，不是另一个轮询 Kanboard 的进程。

Runner 状态：

- `enabled`：允许新 Attempt；
- `draining`：不接新 Attempt，已有 Attempt 继续；
- `disabled`：不接新 Attempt；
- `unavailable`：联合读取算出的状态，不持久化。

## 7. ProjectWorkspace 与 Binding

Project Binding receipt 可以证明 Project identity 曾在某 Machine 上应用，但 v1 receipt 没有可执行绝对路径，
也不能决定多个 clone 中谁是当前可写位置。因此 Binding 不自动覆盖 ProjectWorkspace。

ProjectWorkspace 由显式配置或受信机器端确认，包含 Project、Machine、绝对 workspace、revision 与审计时间。
启用自动化前必须完成真实目录的 Project identity 检查。Runtime Center 不向普通 Project 页面泄露绝对路径；
仅 founder 运维面可查看/修改。

## 8. Session 与 Attempt

manual 和 automatic Task 继续使用完全相同的 Omnigent Session。automatic Attempt 创建时冻结：

```text
assignee, hand
runner_ref, runner_revision
machine_ref, provider_host_ref, workspace identity digest
agent_ref, agent harness
project_workspace_revision
```

绝对 workspace 只用于创建 Session，不进入 Task，不进入公开 Session binding；审计保存稳定引用与 digest。
Retry 复用 Attempt 快照，Runner drain、Agent 配置或 ProjectWorkspace 更新不得劫持已有 Attempt。

## 9. 迁移

- `AutomationLane` → `AutomationRunner`：从旧 placement 解析 Host，经 HostLink 得到 Machine；从 Team/Agent
  harness 得到 Hand。无法唯一推导的 Lane 不自动启用。
- 每个已启用 Project：从旧 default Lane 的 deployment placement 生成 ProjectWorkspace；必须远端核验 Project
  identity 后才标记 confirmed。
- Project Policy：只迁移 enabled/max_concurrency；丢弃 allowed/default Lane 和 route/selector。
- automatic Task：按 assignee 解析并写 `execution.hand`；停止新写 `lane_ref/hand_ref/host_selector`。
- 旧 Task、Lane 字段保留一个迁移窗口只读；dispatcher 不用 legacy 值决定新 Attempt。
- Attempt/TaskSession 的历史 `lane_ref` 保留为历史审计，不重写。

## 10. 产品结果

- Project Task 创建 automatic 工作时只选择 Team Profile，页面展示其 Hand；不选择 Runner 或机器。
- 运行中心统一展示 ProjectWorkspace、Runner、Host/Agent/Harness readiness、活跃 Attempt 与 Session。
- 用户可以清楚回答：Project 在哪、每台机器启用了哪些 Runner、某 Task 为什么可运行/不可运行、实际 Attempt
  最终用了谁。
- 工作台继续是具体 Session 的完整操作面；自动与人工 Session 只用来源徽标区分。

详细施工顺序见
[`project-workspace-runner-implementation-plan.md`](../briefs/project-workspace-runner-implementation-plan.md)。
