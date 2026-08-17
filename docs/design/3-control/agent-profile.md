---
doc: design
title: "Agent Profile — 身份面"
status: current
canon_ref: control
owns: [agent-profile]
summary: "Agent Profile 把 DomainSurface 的 operator 与 Team 的公开 API 编译成同一份与目标无关的发布物；System Profile 管公民本身，Business Role 管一条业务线上的活，两者不是一回事。"
last_reconciled: "2026-08-17"
---

# Agent Profile

## 它解决什么问题

一只 agent 需要知道"我是谁、能用哪些工具"，而这份身份的来源有两处：公民自己声明的
[operator](../glossary.md#operator)，以及 [Team](../glossary.md#team) 声明的业务角色。
两处如果各自维护一份格式，下游装配就要写两套适配代码。
[Agent Profile](../glossary.md#agent-profile) 把两者编译成**同一份与目标无关的发布物**。

## 两类源，一份产物

`agent-profile/` 把两类源真相编译成同一份发布物：

| 源 | 出什么 | 数量 |
|---|---|---|
| [DomainSurface](../glossary.md#domainsurface) 的 [operator](../glossary.md#operator) | System Profile | 7 |
| [Team](../glossary.md#team) 的公开 API | Business Profile | 其余 |

七个 System Profile 与七个有 operator 的公民一一对应：
`goal-manager` `infra-manager` `project-manager` `project-intent-manager`
`workitem-manager` `team-builder` `system-architect`（正文在 `agent-profile/system/policies/`）。

**System Profile 和 Business Role 是两回事，别混。** 前者管一个公民本身（它的不变量、
它的模型该长什么样）；后者管一条业务线上的活。同名的两个"架构师"分别属于这两类。

## 发布物只读，不读源目录

发布物是 `agent-profile/.gen/release/catalog.json`：44 个 profile、58 个资源、
72 份内容 blob。正文全部复制成按内容寻址的 blob（`agent-profile/profile_release.py:10`），
**下游只读发布物，不读源目录**——这样源目录怎么组织都不影响已发布的东西。

## 这一层明确不许有什么

与 [Brain MCP](../glossary.md#brain-mcp)（见 [`brain-mcp.md`](brain-mcp.md)）同一条纪律：不许携带具体是哪只
[手](../glossary.md#hand)、endpoint 地址、任何密钥、目标运行时的文件路径。
这些属于[分发](../glossary.md#distribution)（[`../4-distribution/`](../4-distribution/)）。

## 自检

```bash
python3 domain/compiler/build_surfaces.py --check    # 中间真相有没有漂
python3 agent-profile/ops/compile.py --check          # 发布物与源是否一致
python3 agent-profile/ops/check_drift.py
```
