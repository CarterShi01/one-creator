---
doc: design
title: "Team Profile — OC App 内的业务身份"
status: current
canon_ref: control
owns: [team-profiles]
summary: "业务 Profile 是 Team Capability 中的 Contexture Role 声明；它显式组合 Hand、Skill、Tool 与 connector，并经 Team API 投影成普通 DTO 供其他模块读取。"
last_reconciled: "2026-08-25"
---

# Team Profile

术语：[Capability](../glossary.md#capability) · [Module](../glossary.md#module) ·
[Team](../glossary.md#team) · [Hand](../glossary.md#hand) · [Project](../glossary.md#project) ·
[WorkItem](../glossary.md#workitem) · [Distribution](../glossary.md#distribution) ·
[Cockpit](../glossary.md#cockpit) · [principal](../glossary.md#principal)

Profile 回答“以什么业务身份做、懂哪些程序、可以调用什么、优先跑在哪种 Hand”。它是
`oc_app/capabilities/team/profiles/` 的代码与正文声明，编译进同一个 Contexture application；
`oc_app/capabilities/team/profile.py:42` 定义公共标签，每个子类显式组合自己的装备。

Profile 不复制 WorkItem、Project、Account 或执行状态。Project 当前启用哪些身份属于 Team Module 的
Squad/Placement 运行事实；修改 Profile 本身走代码校验和 OC App 发布。

其他模块不接触 Contexture Role 实例。`oc_app/capabilities/team/declarations.py:12` 把声明投影成
`ProfileDescriptor` / `HandDescriptor`，Team API 再把这些普通 DTO 提供给 Execution、WorkPlan、Infra、
Distribution 与 Cockpit。

Distribution 安装目标无关的 OC App endpoint 与生命周期 adapter；业务 Profile 正文仍由 OC App 在
运行时按 principal/project scope 披露，不在每个客户端复制一份身份真相。

实现锚点：`oc_app/capabilities/team/profile.py:42`、
`oc_app/capabilities/team/declarations.py:12`、`oc_app/capabilities/team/role.py:10`、
`oc_app/tests/check_team_domain.py:1`。
