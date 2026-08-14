---
doc: design
title: "控制面 — Brain MCP 认证编排、owner Resources 与单写路径"
status: current
summary: "Brain MCP 负责认证、persona 能力面、跨域用例次序与补偿；业务事实和正文归 owner，所有结构化运行态写中央 Object DB，Card/DAG 写 Backlog。Context 只经宿主 compiler/Resources 进入 Session。"
canon: control-plane
adrs: ["0115", "0113", "0112", "0111", "0110", "0100", "0099", "0098", "0011", "0008", "0009", "0034", "0041", "0079", "0080", "0081", "0083", "0088", "0089", "0090", "0091"]
last_reconciled: "2026-08-15"
---

# 控制面

## 0. 职责

Brain MCP 是认证、策略、persona 最大能力集合、跨域用例次序、补偿与 transport 入口。它不拥有通用
Agent 判断，也不复制领域或 Storage authority。

## 1. Authority 边界

| Authority | 拥有 | 不拥有 |
|---|---|---|
| Goal/Project/WorkItem | 业务 row、owner、ContextConfig、revision/lifecycle | Resource 正文介质 |
| WorkItem/Work Unit | Artifact metadata、单期文档边界 | Project Git、Memory |
| Backlog | Card markdown 与 DAG | WorkItem 整体验收、lease |
| 中央 Object DB runtime | Record/Session/lease/event/execution/node | Card body/DAG |
| Memory/Desk/Notebook | 各自正文与 mutation | WorkItem/Card 状态 |
| Hermes Provider | 原生 config/cron/session/private state | OC Card/DB/Memory/Desk |
| Team/Infra/Architecture | 能力与部署声明 | 工作运行状态 |

Storage 只提供 custody；Brain 只编排 owner operation。

## 2. Persona 能力面

`brain-mcp/kernel/boundary/persona.py` 定义 Hand、founder Cockpit、public Panel 三个最大注册集合。具体 Tool
数由代码和测试计算，不在 Canon 手工冻结。

```text
HAND_SURFACE  ⊂ COCKPIT_SURFACE
PANEL_SURFACE ⊂ COCKPIT_SURFACE
```

persona surface 是进程爆炸半径，不替代每次 operation 的 principal、visibility、approval 与审计。

## 3. 数据面

认证 transport 注入 principal；owner/visibility scope 在 repository/Resource boundary fail closed。调用方不能
通过 Tool 参数、ContextConfig 或 Provider env 自报 owner。

中央 Object DB 的所有 WorkItem/runtime 查询携 owner_ref。Project shared visibility、Desk principal path 与
Notebook policy 各自裁读。

## 4. 单写路径

```text
业务 mutation
  → owner Manager / application service
  → schema + authorization + CAS/transition
  → 中央 Object DB 或 owner file authority
  → validator / audit / receipt

Card mutation
  → Execution facade
  → Backlog CLI/markdown
  → 中央 lease/event/checkpoint
```

Runner/Agent 不直改 Card 控制态；外部 run 取消先于 lease release。跨域 saga 失败必须产生显式 receipt，
不吞错也不伪造原子成功。

## 5. Owner Resources

Project、WorkItem、Goal、Memory、Desk、Notebook、Team 等 owner provider 直接注册 MCP Resources。
`resources/list` 与 `resources/templates/list` 是发现入口；读取时仍经 owner authorization 与 byte budget。

稳定 URI 用 Resource，搜索/诊断/mutation 用 Tool。Artifact Resource 只给 metadata 与 refs。

## 6. Context 与 Session

`brain-mcp/app/context_compiler.py` 是唯一 compiler。Goal/Project/WorkItem `/context` Resource 与 Runner、
Command、Gateway/Cockpit Action 的 SessionEnvelope 共用它。

ContextPack 只列 owner refs；正文按需 Resources read。Unavailable external authority 明确失败，不能走旧
reader、recovery DB/export 或 Provider private state 兜底。

## 7. Storage 组装

生产地址全部经 Storage Catalog：中央 `oc.object-db`、durable Git、Desk、Provider Home。旧 principal DB 和
exports 只有 recovery purpose；Brain normal runtime 无法解析。

## 8. 不变量

- Brain 编排但不拥有领域 truth；
- principal 只从认证上下文注入；
- capability surface 不等于数据授权；
- WorkItem/runtime 单写中央 Object DB，Card/DAG 单写 Backlog；
- owner Resource 直接注册，无 Context 聚合读面；
- Context compiler 唯一，Session/Resource 不各写一份；
- recovery store 不进入 normal runtime；
- unavailable/denied/conflict 明确分型并安全 egress；
- Provider/Runner 只执行，不拥有业务控制态。

## 9. 验证锚点

```text
brain-mcp/kernel/boundary/persona.py
brain-mcp/kernel/boundary/scope.py
brain-mcp/app/wiring.py
brain-mcp/app/context_compiler.py
brain-mcp/tests/selftest_persona.py
brain-mcp/tests/selftest_goal_project_object_context.py
brain-mcp/tests/selftest_owner_body_resources.py
brain-mcp/tests/selftest_work_dispatch.py
```

---

*维护：认证、persona、owner Resource 或单写路径变化时更新本章。*
