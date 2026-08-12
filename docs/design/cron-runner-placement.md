---
doc: design
title: "Cron 生产者迁移与 Runner Execution Placement"
status: current
summary: "Hermes cron 只保留确定性触发与 Provider 本地维护；业务流程幂等地产生 mode-a WorkItem。Brain 复用 Team Role、WorkItem policy、runner_node 心跳和 work_lease，在服务端选择原生 Hand 或显式 fallback，心跳只影响新租约，不迁移在飞任务。"
canon_ref: workitem-execution
adrs: ["0019", "0034", "0048", "0055", "0091", "0097", "0110", "0112", "0113"]
last_reconciled: "2026-08-13"
---

# Cron 生产者迁移与 Runner Execution Placement

## 0. 决策

OC 不再把“定时到了”解释成“在某个 Hermes Profile 会话里直接做完业务”。统一链路是：

```text
Hermes cron / webhook / Resident sensing
          │ 只做幂等触发
          ▼
Workflow producer ── WorkItem(mode-a) + Backlog DAG ── kick(best effort)
                                      │
                                      ▼
                              Brain claim authority
                                      │
                 Team placement × WorkItem policy × Runner presence
                                      │
                                      ▼
                         work_lease(run_id fencing)
                                      │
                                      ▼
                      Hermes / Claude Code / Codex Runner
```

四条承重规则：

1. `Card.assignee` 永远是 Role，不是 `runner_id`，也不被改写成某台机器。
2. `role.labels.hand` 是 Role 的原生 Hand 和能力物化硬轴；自动降级不能重解释它。
3. `runner_node` 是可丢的在线/健康/容量投影，不是授权、任务队列或执行事实。
4. 最终能否领卡由 Brain 在写 `work_lease` 前判定；客户端轮询竞争不能决定降级。

## 1. 四种身份不得混用

| 概念 | 示例 | Authority | 用途 |
|---|---|---|---|
| Role | `agent://dev` | `team/core/roster.yaml` | 卡要哪种能力与交付边界 |
| Hand engine | `claude-code`、`hermes` | `team/core/hands.yaml` | 原生能力物化与放置层级 |
| Hand seat | `hand://cc-core` | `infra/core/hands.yaml` | 允许使用的具体登录态/机器席位 |
| Runner Node | `core-claude-login-01` | 心跳投影 | 一个正在运行、可领取租约的进程 |

Team Role 只声明原生 Hand 与可选 fallback Hand；WorkItem 的
`allowed_hand_refs/preferred_hand_refs` 可以进一步约束具体席位；Runner 用稳定 `runner_id` 持租约。
上层不应把这四者压成一个 `profile` 字符串。

## 2. Execution Placement 契约

`labels.hand` 继续是唯一原生 Hand。Role 如需自动降级，在同一 Role 节点上显式声明：

```yaml
- name: dev
  labels: {hand: claude-code, project: "*", division: engineering}
  execution:
    fallback_hands: [hermes]
```

有效放置顺序由同一份声明派生：

```text
dev = [claude-code(native), hermes(fallback-1)]
```

不在 `execution.fallback_hands` 中的 Hand 永远不能因“恰好在线”而消费该 Role。fallback 必须：

- 是 `team/core/hands.yaml` 已声明 Hand；
- 与原生 `labels.hand` 不同，列表内唯一；
- 按列表顺序逐级选择；
- 只描述运行放置，不改变该 Role 在任何 Hand 上的资源物化结果。

这避免了两种重复真相：不再在 Workflow 复制“Role 通常属于谁”，也不把运行在线状态写进 roster。

## 3. 服务端路由算法

对一次 automated `work_next`，Brain 按以下顺序 fail closed：

1. owner/tenant 派发闸：只保留本 principal 的卡；
2. WorkItem 自动化闸：必须 active 且 `autonomy == mode-a`；
3. 席位授权闸：请求 `hand_ref` 必须满足 `allowed_hand_refs`；
4. 恢复识别：找出仍由本 `principal/runner_id` 持有的鲜活租约；
5. 对新卡读取 Role placement 与当前 principal 的 Runner Node 投影；
6. 节点只有同时满足下列条件才 schedulable：
   - 心跳在 90 秒窗口内；
   - `health == ok`；
   - `active < capacity`；
   - 声明消费当前 Project；
   - 席位满足本 WorkItem allow-list；
7. 若 `preferred_hand_refs` 中有 schedulable 节点，先在这些具体席位内选层；否则按 Role placement；
8. 选择第一个存在 schedulable 节点的层，同层可由多个 Node 竞争；
9. 只有请求自身的 `runner_id + executor + hand_ref` 位于获选层，才进入原子 lease claim。

节点离线、blocked、容量满都可触发下一层 fallback。`degraded` 不参与新卡领取；它应先恢复健康，
避免续租异常时继续扩大在飞集合。

### 3.1 在飞任务不随心跳搬家

自动降级只作用于**尚无租约的新卡**。已经由 fallback Runner 持有的鲜活租约即使此时原生 Hand
重新上线，仍由原 Runner 续租、恢复和回写；它不会被抢走或双跑。只有终态释放或租约自然过期后，
新的 claim 才重新计算 placement。

因此：

- 心跳是 availability；
- `work_lease(holder, run_id, expires_at)` 是执行 authority；
- `runner_execution` 是外部 Agent live run 的恢复记录；
- Card/DAG 是工作真相。

四者不得合并。

## 4. 心跳与 Storage

现有 `runner_node`/`runner_kick` 已满足当前需求，继续放在
`OC_STORAGE_ROOT/state/tenants/<principal>/oc.db`：

- `online` 由 `last_seen` 与 90 秒窗口现算，不保存布尔值；
- heartbeat 上报 `runner_id/driver/executor/hand_ref/projects/capacity/active/health`；
- Cockpit 只投影这些观测值；
- `runner_kick` 只是单调 wake hint，丢失后普通轮询仍正确；
- DB 不进 Git，也不导出成恢复任务。

声明期席位仍在 `infra/core/hands.yaml`。当前单 principal 部署把 Runner token 视为该 principal 内的信任
边界，`allowed_hand_refs` 是席位约束而非跨 principal 认证替代。未来若开放不互信 Runner，再将 token
注册绑定到 `{runner_id, hand_ref, executor}`；不能通过让心跳字段承担授权来补。

## 5. Cron 分类与迁移规则

### 5.1 保留为 Hermes native no-agent cron

只有不产生可交接业务工作、无需 Role 判断、失败可直接由 Provider 运维处理的确定性任务：

- Usage/learning report 等 Provider 本地报表；
- 预授权的纯 HTTP 通知；
- 确定性采集器；
- Storage 自身的备份/导出命令（目标必须是 Storage Catalog，不再假设 Provider Home 是 Git）。

这些 job 仍不得在 cron 进程内启动业务 Agent。

### 5.2 迁成 Workflow producer

凡是需要模型判断、多个 Role、DAG、重试、审计、HITL、执行产物或跨 Hand 交接的流程：

- cron 只运行薄 wrapper；
- wrapper 计算稳定周期 key，例如 `github-trending-weekly:2026-W33`；
- wrapper 只向 Brain MCP 提交固定模板名、稳定 run id 与已声明 inputs，不携带路径、board 或自由 prompt；
- Brain 的 `work_workflow_start` 只接受仓库中校验通过的 `mode-a` 模板，并在自己的 Storage authority
  内复用 `workflow.py` / `WorkItemService` 幂等创建 WorkItem/DAG；
- producer 使用本次认证 principal 作为 `created_by_ref`，不能伪造 `principal://workflow` owner；
- 成功落图后 best-effort `runner_kick(project)`；
- Runner 按上述服务端 placement 自动推进。

Hermes 容器按 Custody 设计只挂 Provider Home，不持有 `OC_STORAGE_ROOT`。因此不得为了让 cron 直写而给
Hermes 补 Storage 挂载；`workflow_trigger.py → Brain MCP` 这道边界是架构要求，不是部署绕路。只有在
Brain/Storage authority 所在环境做本地维护或离线验证时，才直接运行 `workflow.py instantiate`。

### 5.3 退役

- 已删除 runtime 子命令的 watcher；
- 指向已经不存在的 Home Git 仓库的 backup job；
- Profile 私有 cron 中直接调用 Agent 的重复调度线。

退役应使用 Hermes cron CLI pause/remove，不直接篡改 `jobs.json`。迁移先验证新 producer 可幂等落图，
再移除旧 job，避免双触发。

## 6. Profile 的新边界

Profile 不退役，但从“身份 + 能力 + 调度 + 队列 + 恢复”退化为更准确的三件事：

- Hermes Driver 执行 `Card.assignee` 时选择的 Role identity；
- SOUL、skill、MCP、model、memory 与 Provider 配置的物化载体；
- Hermes live session 的隔离边界。

Profile 不再拥有 cron 计划、Card 队列、并发、lease、重试或业务恢复。Notebook gardener/synthesizer
等原 Profile cron 应迁成根级 no-agent producer；Hermes Driver 领取卡后仍按 assignee 使用同名 Profile，
所以角色能力没有丢失，只是调度权回到了 Brain。

## 7. 当前迁移表

| 现有 job | 结论 |
|---|---|
| `github-trending-weekly` | 已迁移；根级 no-agent wrapper → Brain producer，稳定 ISO week key、mode-a、kick |
| `oc-self-evolution-weekly` | 已迁移；同上 |
| `team-builder-checkup-weekly` | 已迁移；同上 |
| `notebook-gardener-weekly` | 已从 Profile agent cron 迁成单卡 Workflow + 根级 producer |
| `notebook-synth-weekly` | 已从 Profile agent cron 迁成单卡 Workflow + 根级 producer |
| `wf-resume-watch` | 已删除；Backlog DAG + Runner 已取代 checkpoint watcher |
| `hermes-home-backup` | 已删除；Provider Home 已不是 Git authority |
| `oc-learning-report` | 保留 no-agent Provider 本地确定性任务 |
| `idea-factory-daily` | 保持暂停，待数据源决策，不借本次迁移擅自启用 |
| `idea-top3-lark` | 保留 no-agent；导入已修正并现场运行成功 |
| `oc-reflux-reflect` | 已迁移并恢复；根级 no-agent wrapper → `oc-reflux-reflect-weekly` Workflow producer，稳定 ISO week key；空队列是健康 no-op |

## 8. 失败语义与可观测性

- 没有 schedulable placement：零派发，响应输出 routing reason；Card 保持可领取，不改状态。
- 心跳库不可读：自动领取零派发；人工路径与任务真相不伪造在线状态。
- kick 失败：producer 仍成功，最多等待普通 poll。
- producer 重试：稳定 run id 得到同一个 WorkItem/root graph；即使仓库模板已更新，也验证既有实例的
  owner/project/workflow_ref 后复用其旧 DAG，不用新模板重写同一周期的在飞实例。
- Driver 崩溃：租约续期停止；到期后由当前 placement 重新决定。
- 在飞 Node 心跳暂失但进程仍续租：租约继续权威；不因 Presence 单独复制任务。

Cockpit 继续展示 Runner online/health/active/capacity；领取响应增加 placement 过滤计数，使“为什么没有卡”
可诊断，而不是静默空集合。
