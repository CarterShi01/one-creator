---
doc: design
title: "OPC Cockpit — founder-facing operating surface · 状态压缩 · 路由入口"
status: draft
adrs: []
last_reconciled: "2026-07-22"
---

# OPC Cockpit

> 交接版认知:本文先钉住 v1.0.0 之后的新阶段方向,供后续 agent 接手实现。它不是业务 PRD,
> 也不是新一套编排器,而是把现有 OC 能力提升成 founder 每天面对的一个操作面。

## 1. 重新分层

原先按工具 / runtime 分层容易从实现细节出发。OPC 要从"一人公司如何运转"出发:

```text
L5 Founder Cockpit
  founder 每天面对的唯一入口:聚焦、决策、状态、路由。

L4 Operating Loops
  机会循环、实验循环、交付循环、学习循环、成本循环。

L3 Control Plane
  对象模型、状态机、晋级门、账本、权限、路由。

L2 Capability Plane
  team roles、skills、MCP、workflow、idea-factory、notebook、Lark。

L1 Runtime Plane
  Hermes、brain-mcp、Claude Code、Codex、Docker、cron、git、router。
```

关键判断:OPC 缺的不是更多 L1/L2 工具,而是 L5/L4 的状态压缩与决策入口。

## 2. Cockpit 定位

OPC Cockpit = **总控仪表盘 + 路由入口 + 状态压缩器**。

它不是:

- 不是第二个 Hermes webui。
- 不是第二个 kanban 真相源。
- 不是把所有工具 UI 复制一遍。
- 不是新的自动决策器。

它是:

- founder-facing operating surface。
- 只读聚合为主,少量动作按钮调用既有控制面。
- 把底层"卡、工具、日志、cron、成本、机会"压缩成"今天该看什么 / 该决策什么 / 该去哪交互"。
- 每个模块提供 `inspect` 与 `route`:查看证据,或跳转到真正交互面。

## 3. 真相源边界

Cockpit 必须是 projection,不能成为第三个真相源。

```text
Truth sources:
  看板真相      = Hermes / kanban.db
  团队真相      = team/core/*.yaml
  知识真相      = notebook / hermes-home memory
  机会源        = idea-factory top-3 / 后续 opportunity feed
  成本源        = usage telemetry / router / logs
  系统源        = infra/system.yaml / doctor / worker logs

Cockpit:
  只读聚合
  生成 read model
  动作按钮调用既有入口
```

写动作的规则:

- `approve / unblock` -> 调 brain-mcp / kanban 既有控制面,不直写 DB。
- `deposit learning` -> 调 `learn_deposit`。
- `start work` -> 路由到 `/work` / 对应执行器。
- `open source` -> 跳 Hermes webui / SilverBullet / idea-factory / Lark / repo。

## 4. 一等对象

Cockpit 不应直接展示一堆工具状态,而要围绕 OPC 的业务内核对象展示。

候选对象:

```text
Signal        外部或内部信号
Idea          未验证想法
Opportunity   结构化机会
Bet           决定下注的方向
Experiment    最低成本验证动作
Initiative    已进入正式推进的主线
WorkItem      看板卡 / 执行任务
Decision      决策记录
Outcome       结果和证据
Learning      沉淀结论 / skill / memory
CostEvent     token / 时间 / 注意力成本
FocusState    当前主线和不做清单
```

这些对象可以先不进独立数据库。第一阶段可由 projection 从现有系统派生,但代码里要先有这些名字,
否则前端只会退化成"系统监控面板"。

## 5. idea-factory 的位置

`idea-factory` 是 OPC 的 **Opportunity Factory / 机会雷达**,不是普通 MCP 工具。

现有通路:

```text
idea-factory top-3
  -> DMZ 消毒代理
  -> workflow idea-top3-to-cto
  -> cto 拆卡
```

顶层上更合理的通路:

```text
idea-factory top-3
  -> Opportunity Queue
  -> founder / ruthless-vc / pm / researcher triage
  -> Bet or Kill/Park
  -> Cheap Experiment
  -> 通过后再进入 cto / delivery
```

也就是说,`idea-top3-to-cto.yaml` 后续应该被 `opportunity-triage` 前置或替代。
不要让 CTO 成为机会判断第一站。CTO 处理已通过机会门的执行拆解。

## 6. 第一屏

Founder Daily Board 第一版建议 8 块:

```text
Focus
  当前主线 / 本周最多 3 个重点 / 不做清单。

Decision Queue
  等 founder 判断的机会、实验、硬门、成本异常。

Opportunity Radar
  idea-factory top-3 / 市场信号 / 新机会候选。

Active Experiments
  正在验证什么、成本多少、成功标准、到期时间。

Work Pipeline
  ready / running / blocked / done 的真实看板状态。

Cost & Bandwidth
  今天 token、时间、人工注意力花在哪。

Learning Feed
  哪些结论值得沉淀,哪些 skill / 流程变强。

System Health
  brain-mcp、cron、router、DMZ、Lark、notebook 是否健康。
```

每块只做三件事:

- 给 founder 一个压缩判断。
- 给证据链接。
- 给下一步路由按钮。

## 7. 代码落点建议

先做薄 read model,再做对象状态机。

```text
opc/
  domain/
    objects.py        # Opportunity / Bet / Experiment / Decision 等类型
    transitions.py    # Idea -> Opportunity -> Bet -> Experiment
    gates.py          # human gate / cost gate / evidence gate
  adapters/
    brain_mcp.py      # 看板/卡/队列
    idea_factory.py   # top-3 / opportunity feed
    usage.py          # 成本账
    notebook.py       # 学习/知识
    health.py         # infra/doctor/logs
  projections/
    cockpit.py        # 聚合成 Founder Daily Board read model
  api/
    server.py         # /api/cockpit
  web/
    ...               # OPC Cockpit 前端
```

MVP 可以只落:

```text
opc/adapters/*
opc/projections/cockpit.py
opc/api/server.py
```

前端第一版只消费 `/api/cockpit`,不要先做复杂写操作。

## 8. MVP 验收

第一版成功标准:

- 打开一个页面,founder 能在 30 秒内知道今天最该处理什么。
- 页面显示至少 5 类真实数据:看板、idea-factory、成本/usage、学习、系统健康。
- 每个模块都有来源链接或路由按钮。
- 不新增任何真相源写路径。
- 不破坏现有 Hermes webui / brain-mcp / workflow。

## 9. 下一位 agent 的第一步

建议先做 discovery spike,不要直接写前端:

1. 列出 Cockpit 第一屏每块需要的最小字段。
2. 为每个字段标注 truth source 与读取方式。
3. 写 `opc/projections/cockpit.py` 的静态 schema 示例。
4. 再实现 adapters,最后接一个极简前端。

优先级:状态压缩和路由 > 视觉完整度 > 写操作。
