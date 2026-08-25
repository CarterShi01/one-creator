---
doc: design
title: "Activity — 席位与机器的有时效观测"
status: current
domains: [activity]
canon_ref: infra
owns: [activity]
summary: "Activity Module 保存 AgentNode presence、机器 session inventory 与 dismissal；freshness、schedulable 和 candidate 都从同一政策即时投影，观测永不替代 Infra、Project、Card 或 lease authority。"
last_reconciled: "2026-08-25"
---

# Activity

术语：[Application](../glossary.md#application) · [Candidate](../glossary.md#candidate) ·
[Capability](../glossary.md#capability) · [Hand](../glossary.md#hand) ·
[Project](../glossary.md#project) · [Runner](../glossary.md#runner) · [Team](../glossary.md#team) ·
[WorkItem](../glossary.md#workitem) · [truth](../glossary.md#truth)

## 它解决什么问题

Infra 只说明应该有哪些席位，不能回答它们此刻是否在场、是否健康，也不能发现哪些工作目录有真实
Agent 活动却尚未成为 OC Project。Activity 保存这些带时间的观测，并明确陈旧数据的含义。

## 两类观测

`oc_app/modules/activity/domain/entities.py:13` 定义：

- `AgentNode`：runner/interactive 席位最后一次 presence，含 Hand/Machine ref、projects、capacity、
  active、health 与 server time；
- `MachineActivity`：一台机器整体替换的 session sightings，加上人只增不改的 directory dismissals。

后到的 heartbeat/scan 是当前答案，不使用 revision/CAS。interactive 的 capacity 必须为 0；runner 只
声明允许 projects，不声称当前 interactive project。已锚定 Project 的 sighting 不能带会话正文 hint。

## Freshness 是三态规则

Activity policy 在 `oc_app/modules/activity/adapters/scan.yaml:1` 声明 runner/interactive freshness、
retention 与 candidate 窗口。`oc_app/modules/activity/domain/observations.py:93` 将新鲜行标为 fresh，
过期或不可解析标为 unknown；“没听到”不等于“确认 offline”。

`schedulable` 只返回 fresh、health=ok 且有余量的 runner，是 Execution placement 的前置过滤；Card、
lease 与路由策略仍由 WorkPlan/Execution 拥有。Candidate 是
`有效 sightings - 已有 Project 锚 - dismissals` 的即时差集，不是待办 truth。

## 入站与探针

Activity API 有 beat、scan、dismiss、query 四个用例；Runner heartbeat 走 machine API，通用 Agent
可走 Activity Capability。部署到 Hand 机器的 stdlib probe 位于
`distribution/package/activity_probe/probe/`，只读本地会话痕迹，失败不能影响被观测工作。

Panorama 在 Application 边缘 join Infra seats、Team placements 与 Work facts；这些 foreign facts 由
Bootstrap 注入，Activity Repository 不复制它们。

实现锚点：`oc_app/modules/activity/domain/entities.py:13`、
`oc_app/modules/activity/domain/observations.py:93`、
`oc_app/modules/activity/application/service.py:8`、
`oc_app/modules/activity/adapters/objectdb_repository.py:1`、
`oc_app/capabilities/activity/role.py:6`。
