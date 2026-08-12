---
doc: design
title: "团队 — team-as-code 与 Role×Hand 运行模型"
status: current
canon_ref: team-abstraction
adrs: ["0113", "0112", "0110", "0037", "0036", "0034", "0025", "0007"]
last_reconciled: "2026-08-12"
---

# 团队(team-as-code)

Team 是一组 **as-code 声明、可投影到不同 Hand、可重建**的 Role 与能力绑定。`team/` 是蓝图，各 Hand 的原生 profile/subagent/config 是投影实例。坐标系的 canonical 见 [team-meta-model.md](team-meta-model.md)。

## 1. 三层概念

| 层 | OC 概念 | 含义 |
|---|---|---|
| L3 | Team / Work graph | 规划、Role 协作、WorkItem/Card DAG |
| L2 | Role / profile | 稳定身份 `agent://<role>`，包含 persona/描述/边界 |
| L1 | skill / MCP / plugin / command / hook | Role 使用的能力与交互部件 |

`profile ≠ skill/MCP`。Role 是节点，能力是挂在节点上的资源。

## 2. Role 与 Hand 必须分开

Role 回答“谁/做什么”，Hand 回答“用哪个 agentic runtime 执行”。每个 Role 必须显式声明:

```yaml
labels:
  hand: hermes | claude-code | codex
  project: "*" | <slug>
  division: <path>
```

`hand:none` 已退役。它曾同时暗示“Brain 原生”、“Hermes profile”和“无外部拉卡器”，把身份、权威和 lifecycle 混成一个值。现在:

- `hand: hermes`: 真实归属 Hermes Hand。
- `role_hand(role)`: 返回真实 Hand，Hermes Role 返回 `hermes`。
- `external_executor(role)`: 兼容名，返回 Role 原生 Hand；Hermes/CC/Codex 都进入统一 Runner 拉卡面。

## 3. Hermes 在 Team 中的精确位置

Hermes 在 Team 中与 CC/Codex 平级，只是具有额外 resident lifecycle:

- Gateway/外部事件长连接。
- cron/background trigger。
- provider-private profile/session/memory continuity。
- 按明确 Role 启动 resident run。

这些不使 Hermes 成为 Brain、业务 orchestrator、Card/DAG、OC Memory 或 Storage authority。Hermes Role 的业务写入与其他 Hand 一样只经 Brain MCP。

## 4. 蓝图到实例

```text
team/core/roster.yaml + core/roles/<role>.md + core/catalog.yaml
                ↓ resolver + Manifest IR
team/.gen/profiles/<role>/ + agent cards + hand manifests
                ↓ per-Hand adapter
├─ Storage provider.hermes.home/profiles/<role>
├─ Claude Code .claude/agents/<role>.md
└─ Codex profile/AGENTS 投影
```

- `roster.yaml`: Role、labels、能力 binding、边界的单一手写源。
- `catalog.yaml`: skill/MCP/plugin/command/hook 能力目录。
- `hands.yaml`: Hand descriptor 和投影 adapter 契约。
- `.gen/`: 可重建产物，不是新 authority。

Hermes adapter 会对所有 `hand: hermes` 的 OC Role 统一禁用原生 `kanban` toolset，确保 Card/DAG 只有 Brain Execution + Backlog 一份 authority。

## 5. 组织图不是指挥链

`division` 是分类/继承 selector，不会自动产生逐级派活。规划 Role(当前默认 CTO)将目标拆成 DAG，在创始人显式确认后调 Brain `team_commit`。Brain 创建 WorkItem/Backlog Card，再按 assignee 的 Role→Hand 归属交给执行面。

CTO 是业务编排 **Role**，不是一个新的系统 authority；它不直写 Backlog/DB。`kanban-orchestrator` 仅是历史兼容 skill slug，不表示 Hermes Kanban 仍存在。

## 6. 触发与 Role 正交

Role 只定义 who/what/where(`hand`)，不定义 when/how-often。

- CC/Codex Role: 通常由人在 `/work` 领取。
- Hermes Role: 由 chat/Gateway/cron/外部事件明确启动。
- Workflow/cron: 只是 trigger source，不成为 WorkItem/Card 所有者。

Resident 代表“无需临时启动 Provider”，不代表“扫到卡就自动跑”。旧 Hermes dispatcher/bridge 已退役。

## 7. `/team` 与治理 Role

| 面 | Role/组件 | 边界 |
|---|---|---|
| 咨询 | `team-consult`(`hand: hermes`) | 读实时 roster 并推荐，不落卡 |
| 议事 | `team-discuss`(`hand: hermes`) | 主持 panel 并产 memo，不落卡 |
| 规划 | `cto` 或其他规划 Role | 草拟 DAG，确认后经 Brain `team_commit` |
| 团队治理 | `team-builder`(`hand: hermes`) | 调 team-ops 工具改 as-code 并重新投影 |
| 自我演进 | `oc-revolution`(`hand: hermes`) | 只提案，落地仍走正常变更链 |

Team MCP 只管 Team 真相与工具编排；项目进度不在它里直读 Backlog，需同时查 Brain `work_*`/`recall_board`。

## 8. 验证与维护

- `validate_roster.py`: schema、selector、资源引用、Role↔Hand、生成物漂移。
- `gen-profiles.py`: 重生 Hermes/Agent Card 产物。
- `team-ops/checkup.py`: 结构债、路由质量、使用情况。
- `infra/infra-ops/validate.py`: Hermes 双身份与 forbidden authorities。

新增 Role 时必须同时给定真实 Hand 与不做什么；新增 Hand 时只增 descriptor + adapter，不修改 Role 业务语义。

## 相关

- [Interaction Alignment](interaction-alignment.md)
- [Control Plane](control-plane.md)
- [Platform Projection](platform-projection.md)
- [Storage Custody](storage-plane.md)
