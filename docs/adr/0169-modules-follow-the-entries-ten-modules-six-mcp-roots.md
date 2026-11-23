---
id: "0169"
title: "收拢之后的模块边界：十个业务模块，六个 MCP 根；自动化是一个模块五个组件，别的模块只经 MessageSink 写消息"
status: accepted
date: 2026-11-23
decision: "业务模块收成 account、agent、audit、authorization、automation、project、space、system、team、work 十个，与前端一级入口对应。新 agent 模块拥有 Agent 的会话（原 reconciliation）、自述、名册组合与断开协调；automation 模块把 message、notifications、information、automation、resident 合成 inbox、router、delivery、sources、reports 五个组件，组件单向依赖，对外只有一个门面和一个生产者端口 MessageSink；system 模块收下 operations、distribution、plan 与存储健康。团队管理拍平成 team 根下的普通 Tool 与 Skill，team-consult 删除，team-discuss、project-learner、personal-assistant 分别变成团队动作 team/discuss、项目动作 project/review-portfolio 和自动化的 Skill automation/personal-assistant。audit 不再是 MCP 根，回执只由 owner 经内部端口写。MCP 根从十个变成 agent、project、work、team、automation、account 六个；搬家的节点沿用原节点 id，旧凭据里的旧根名经别名表映射。这一批不改 HTTP 路径（Agent 会话另加 /v1/agent/*）、不改表与迁移、不改消息与提醒规则。"
why: "同一件事散在多个模块和多个根下：Agent 的会话叫 reconciliation，消息、推送、外部事件、定时上报和中控是五个模块却是一个页签，运维、分发、套餐各占一个目录，团队管理藏在 team/ops 下，audit 根让 Agent 可以自报回执。模块地图与前端一级入口对不上，新人和 Agent 都找不到东西。产品负责人 2026-11-23 批准按入口收拢，要求行为不变、设计可维护。"
deciders: [founder, architect]
tags: [modules, automation, agent, system, team, audit, mcp]
project: "one-creator"
depends_on: ["0158", "0161", "0167", "0168"]
related_to: ["0153", "0163"]
design_refs: ["20-modules/modules", "10-application/application", "30-interfaces/mcp", "30-interfaces/http"]
supersedes: null
superseded_by: null
---

# 0169. 收拢之后的模块边界

设计稿 `docs/briefs/module-consolidation-design.md`（末尾有「实施结果」），实施计划 `docs/briefs/module-consolidation-plan.md`，
交接 `docs/briefs/module-consolidation-handoff.md`。模块地图与「前端一级入口 ↔ 后端模块」表在
[`docs/design/20-modules/modules.md`](../design/20-modules/modules.md)。

## 决策

1. **十个业务模块**，与前端一级入口对应：Agent → `agent`，项目 → `project`，工作 → `work`，团队 → `team`，自动化 → `automation`，
   系统 → `space`（文件）、`account` 与 `authorization`（设置 › 成员与权限）、`system`（访问地址、版本更新、诊断）。`audit` 没有入口，只供读。
2. **`agent`**：会话（上传 → 方案 → 批准 → 应用，表仍是 `reconcile_*`）、自述、名册组合、断开协调。MCP 上会话 Tool 为
   `agent/list-session-targets`、`list-sessions`、`get-session`、`submit-session`、`decide-session`、`resume-session`；HTTP 新增 `/v1/agent/*`，
   `/v1/reconciliation/*` 作为别名（`ApiRoute.alias_of`）保留到客户端都改用新路径。
3. **`automation` 一个模块五个组件**：`inbox`（消息、处置、类型目录、资料变更消息）、`router`（席位、说明书、处理记录、在等谁、铃铛）、
   `delivery`（浏览器推送、Agent 唤醒）、`sources`（外部事件）、`reports`（Agent 上报的 Provider 与定时）。
   依赖：router 经组装注入读 inbox、router 实现 delivery 的唤醒闸端口、sources 只经 `MessageSink`、reports 不依赖其他组件；
   组件内的线在 `automation/assembly.py`，跨模块的线仍在组合根。
   别的模块只依赖 `automation.api`：`MessageSink`（publish / resolve / withdraw / open_for / open）与 `is_router_connection`。
   `automation.api` 不 import 任何模块。MCP 是一个根 `automation`，子 Role `inbox`、`router`、`sources`、`reports`，
   根上有 Skill `review` 与 `personal-assistant`。
4. **中控的可见范围不变**：上限为 `automation/inbox`、`automation/router`、`automation/review` 三个精确路径，看不到外部事件、上报与个人助理。
5. **`system`**：`instance`（访问地址、版本更新）、`health`（健康消息、存储健康）、`distribution`、`plan`（仍整目录原生编译并打戳）。
6. **团队**：`team/ops` 拍平，团队管理是 `team` 根下的普通 Tool 与两个 Skill（`inspect-team`、`govern-team-change`）；团队只是领域专家的名册。
   `team-consult` 删除；`team-discuss` 成为动作 `team/discuss`；`project-learner` 成为项目动作 `project/review-portfolio`；
   `personal-assistant` 成为 Skill `automation/personal-assistant`（做法是 Skill，和其他模块一致；它不是按钮，不进动作目录）。
7. **审计**：删除 `audit/append` 与 `POST /v1/receipts`；回执由改数据的 owner 经内部端口 `ReceiptWriter` 写；`GET /v1/receipts` 保留。
8. **升级不丢东西**：搬家的 MCP 节点沿用原节点 id（种子生成器的 `RENAMED_REFS`）；核心迁移时已批准的团队改动优先，
   用户改过的待删成员保留为用户成员；用户从已删 Tool 绑出的工具使升级被拒并报出（`bound_to_retired`）。
   已签发凭据里的旧根名经只读别名表映射（`information` → `automation/sources`、`resident` → `automation/reports`、
   `reconciliation` → `agent`、`team/ops` → `team`、`audit` 丢弃），不要求重新签发。
   迁移 id、owner、SQL 原文与注册顺序不变（冻结在 `storage/storage-ops/migration-identities.json`），本批不加迁移。

## 后果

- 好：模块地图与界面一一对应；自动化的五块代码有了明确的内部边界与一个对外端口；`check_domain_layout` 重新通过。
  按构建结果：业务模块 16 → 10；Runtime MCP 根 10 → 6，节点 256 → 249（Role / Skill / Tool 67 / 76 / 113 → 58 / 79 / 112）；
  Architecture 16 / 1 / 5 → 15 / 1 / 5；通用 HTTP 路由 78 → 83（+6 `/v1/agent/*`，−1 `POST /v1/receipts`）；
  动作 48 → 50（交给 Agent 29，直接执行 21）；内置成员 38 → 34；表 51、迁移 49 不变；资源登记表声明的 SQL 表 38 → 43。
- 代价：Hermes 必须与 OC 一起升级（旧 Hermes 找不到 `resident` 根）；`ApplicationServices` 的通道名、`/v1/reconciliation/*`、
  `oc_app/modules/notifications.py` 别名暂留；已部署的旧插件若用旧 import 路径，靠别名维持。
  外部事件 `GET /v1/information/connections` 返回的 `source_ref` 字符串随文件搬家改了路径（状态不变）。
- 未做：设计稿第十一节（自动化缺陷、命名统一、前端改用新路径）。
