---
doc: design
title: "交互对齐 — Hand ↔ Brain 的统一语义面"
status: current
summary: "Hermes/Claude Code/Codex 是平级 Hand；Hermes 另具 Resident Agent Provider lifecycle。所有持久业务读写统一经 Brain MCP，Provider Home 只保留原生运行态。"
adrs: ["0113", "0112", "0110", "0094", "0093", "0091", "0089", "0009"]
last_reconciled: "2026-08-12"
---

# 交互对齐(Hand ↔ Brain)

## 1. 当前角色合同

Hermes 只有两个系统身份:

1. **Hand**: 与 Claude Code、Codex 平级，执行 roster 中 `hand: hermes` 的 Role。
2. **Resident Agent Provider**: 维持 Gateway/会话/profile/cron，接收外部事件并启动明确的 resident run。

Hermes **不是** Brain、业务 orchestrator、WorkItem/Card/DAG authority、OC Memory authority 或 Storage authority。`provider.hermes.home` 是被 Storage Catalog 纳管的 Provider 私有根，不是 OC 业务数据根。

## 2. 四层与依赖方向

```text
CLI / Cockpit / Gateway / WebUI
              ↓
Brain MCP(认证、业务语义、组合、门禁)
              ↓
Business Modules(Project/Goal/WorkItem/Execution/Memory/Team/...)
              ↓
Storage Catalog + 介质适配器(Git/Backlog markdown/DB/Provider Home/Desk)
```

- Hand 只持意图、Role 和逻辑 ref，不拼底层路径。
- Brain 只调业务模块，不把 Hermes 当作数据库。
- 业务模块通过 Storage port 解析逻辑 store id。
- 介质适配器实现文件/DB/Git/Backlog 细节，不上浮业务语义。

## 3. 交互面是薄适配，不是新 authority

CC/Codex 的 slash command、Cockpit 按钮、Hermes chat/Gateway 是不同入口，但都要收敛到同一组 Brain 意图:

| 意图 | 手侧入口 | Brain 面 | 权威落点 |
|---|---|---|---|
| 当场执行 | `/next` / `/work` | `work_next` / `work_context` / `work_signal` / `work_alive` | WorkItem + Backlog + lease/run-event |
| 规划并落图 | `/do` / `/work plan` | `team_surface` / `team_commit` | WorkItem + Backlog Card DAG |
| 学习回流 | `/learn` | `learn_deposit` | Storage `project.memory` / `memory.global` |
| 读取上下文 | `/brain` / recall | `recall_*` / `work_*` | 各业务域 authority |

Hermes 不得因为运行在内网或持有 Provider Home 就绕过这条链。它要建 WorkItem、写 Card、存 OC Memory 时，与 CC/Codex 一样调 Brain MCP。

## 4. `role_hand` 与 execution lifecycle 正交

`role_hand(role)` 回答“这个 Role 由哪只 Hand 执行”，因此 CTO 等 resident Role 返回 `hermes`，不是 `None`。

`external_executor(role)` 只回答“它是否需要从 `/work` 外部拉取”:

- `claude-code` / `codex` → 返回对应 Hand，候选卡进拉取面。
- `hermes` → `None`，由 Gateway/cron/外部事件显式启动 profile run。

**Resident 不等于 autonomous scheduler。** 卡的存在不会自动启动 Hermes；这是删除旧 dispatcher 后必须保持的边界。需要定时执行时，cron 声明应明确启动某个 Role/run，而不是扫 Card authority。

## 5. 数据与记忆

- `provider.hermes.home/{config.yaml,profiles,sessions,memories,cron,...}`: Hermes 原生 continuity，由 Provider adapter 读写。
- `memory.global` / `project.memory`: OC 共享 Memory authority，由 Brain Memory 域读写。
- `work.unit` + principal `oc.db`: Card/DAG/lease/run-event authority。
- `desk.*`: 独立于 Project 的中心工作空间。

Brain 可将 Hermes `MEMORY.md`/`USER.md` 作为可选精选输入，但不得将它们当作 OC Memory 的写入根。

## 6. 硬不变式

1. Roster 的每个 Role 显式声明真实 Hand，禁止 `hand:none` 暗示“Hermes/Brain 原生”。
2. 所有 `hand: hermes` 的 OC profile 物化时统一禁用 Hermes 原生 `kanban` toolset。
3. OC 业务代码不读 `HERMES_HOME`/子根环境变量自行寻址；未配 Storage 就 fail closed。
4. Team MCP 不直读 WorkItem/Backlog；进度查询回 Brain `work_*`/`recall_board`。
5. Hermes Kanban/dispatcher/bridge 是已退役历史，不是兼容层或回滚后端。
6. 镜像、容器、二进制复用只是 deployment packaging，不改变组件 identity/authority。

## 7. 机械闸

- `infra/core/components.yaml` 的 `agent_provider_contract` 机械校验 Hermes 双身份、状态根、业务写入门与 forbidden authorities。
- `validate_roster.py` 拒绝缺失/`none`/未知 Hand。
- Agent Profile 编译器表达 Hermes Role policy，Distribution Hermes renderer 注入
  `disabled_toolsets: [kanban, ...]`。
- Storage path-boundary gate 拒绝 OC 业务层自行构造 Provider/Storage 物理路径。

## 相邻真相源

- [Storage Custody](storage-plane.md)
- [Control Plane](control-plane.md)
- [Execution Model](execution-model.md)
- [Team Meta Model](team-meta-model.md)
- [Command Surface](command-surface.md)
