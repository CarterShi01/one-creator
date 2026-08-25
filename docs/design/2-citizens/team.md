---
doc: design
title: "Team — 业务身份、装备与运行治理"
status: current
domains: [team]
canon_ref: citizens
owns: [team]
summary: "Team 的 Profile/Skill/Tool/Hand 是 Contexture-native Capability 声明，Team Module 将其投影成普通 DTO，并独立管理 Squad、Placement 与 DraftDecision；它不拥有工作事实。"
last_reconciled: "2026-08-25"
---

# Team

术语：[Team](../glossary.md#team) · [Capability](../glossary.md#capability) ·
[Module](../glossary.md#module) · [Application](../glossary.md#application) ·
[Adapter](../glossary.md#adapter) · [Hand](../glossary.md#hand) ·
[Project](../glossary.md#project) · [WorkItem](../glossary.md#workitem) ·
[Distribution](../glossary.md#distribution) · [Cockpit](../glossary.md#cockpit) ·
[truth](../glossary.md#truth)

## 它解决什么问题

系统需要知道有哪些业务身份、每个身份在哪种 Hand 上运行、懂哪些程序、够得到哪些 connector，以及
某个 Project 当前启用谁。Team 回答“谁来做、具备什么”，不回答“做什么”和“完成了吗”。

## 两种不同生命周期

| 事实 | 声明/存储 | 变更方式 |
|---|---|---|
| Profile、Skill、Tool、Hand、roster | `oc_app/capabilities/team/` | 改代码/正文、校验、发布 |
| Squad、Placement、DraftDecision | `oc_app/modules/team/` 的 repository | Team API command |

Profile 是 Contexture `Role` 的业务化声明。`oc_app/capabilities/team/profile.py:42` 只持 hand、division、
project、model、fallback、connectors、plugins 等标签；每个子类显式组合自己的 Skill 与 Tool，公共基类
不暗中发装备。

Capability 对象不能泄漏给其他模块。`oc_app/capabilities/team/declarations.py:12` 把 Profile/Hand 投影成
`ProfileDescriptor` / `HandDescriptor`，`ContextureProfileCatalog` 作为 Team Application 的输入
Adapter；Execution、WorkPlan、Infra、Distribution 与 Cockpit 只读 Team API 的普通 DTO。

## 运行治理

`oc_app/modules/team/application/service.py:27` 提供 roster/resource/hand 查询、selector scope、Project
Squad 开关、draft 创建与决定、placement 视图。非 founder 只能操作 allowed project 的 Squad；只有
founder 能决定 draft。

批准 draft 只产生带决定的治理记录，不直接改 Profile/Skill 源文件。真正改变声明仍须走代码 diff、
校验和发布，因此 draft ledger 不是第二份 Team truth。

Team 的外部 connector 统一经 Gateway adapter；凭据由网关保管，不复制进每只 Hand 或 Profile 正文。

实现锚点：`oc_app/capabilities/team/profile.py:42`、
`oc_app/capabilities/team/declarations.py:12`、`oc_app/modules/team/api/facade.py:9`、
`oc_app/modules/team/application/service.py:27`、`oc_app/capabilities/team/role.py:1`。
