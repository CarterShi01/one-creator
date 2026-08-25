---
doc: design
title: "Team Profile — OC App 内的业务身份"
status: current
canon_ref: control
owns: [team-profiles]
summary: "业务身份是 OC App Team 域里的 Contexture Role；它在运行时绑定工具、技能和 Hand，不再编译成由 Distribution 分发的第二份 Profile release。"
last_reconciled: "2026-08-24"
---

# Team Profile

一个 profile 回答“谁来做、会什么、可以调用什么”。它是 OC App [Team](../glossary.md#team) 域中的代码声明，而不是
独立控制面或安装包内容。`oc_app/capabilities/team/profile.py` 定义公共形状，
`oc_app/capabilities/team/profiles/__init__.py` 汇集业务身份，`oc_app/capabilities/team/role.py` 把它们直接
编译进 Contexture application。

Profile 可以声明[Hand](../glossary.md#hand)、技能、外部工具和 OC App capability，但不复制
[WorkItem](../glossary.md#workitem)、[Project](../glossary.md#project) 或
Account 数据。项目启用集合是 Team 域的运行时状态；修改 profile 本身走代码 review 和 OC App
发布，不通过可变 YAML writer。

[Distribution](../glossary.md#distribution) 不读取 Team 源码，也不分发 profile 正文。它只根据
`.gen/oc-app-capability-manifest.v2.json` 为 Claude Code、Codex、Hermes 安装同一个 OC App MCP
endpoint 与生命周期 adapter。这样角色源数据始终留在 OC App，换客户端不会产生身份副本。

自检由 `oc_app/tests/check_team_domain.py`、`oc_app/tests/check_application_root.py` 和
`tools/distribution/compile_capability_manifest.py` 共同守护。
