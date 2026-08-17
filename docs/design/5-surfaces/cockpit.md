---
doc: design
title: "触达面 — 人、手、执行器三条进来的路"
status: current
canon: surfaces
owns: [cockpit]
summary: "同一份业务真相有三个入口：座舱给人，命令面给交互中的手，Runner 给自动执行。三者共用同一个控制中心与同一套边界闸，各自只做自己那种接收者需要的裁剪；座舱本身是四个按受众分开的进程。"
acceptance_questions:
  - "人和 agent 分别通过什么方式操作这个系统，各有几条路？"
  - "座舱由哪几个进程组成，公网那一端为什么不许有业务逻辑？"
  - "一只手在会话里能用哪些命令，它们是按什么切分的？"
  - "自动执行的任务是怎么被领走并跑起来的，谁保证不会被两个人同时领？"
  - "换一只手需要改哪些地方？"
last_reconciled: "2026-08-17"
---

# 触达面

## 这一枝解决什么问题

同一份真相有三类接收者，它们要的东西完全不同：**人**要少到能一眼决策；
**交互中的 agent** 要恰好保真的现场；**自动执行器**要一份明确的任务和一个隔离的工作区。

只做一个入口伺候三者，结果一定是三边都别扭。所以有三条路——座舱给人，
[命令面](hand-agent.md)给交互中的手，[Runner](../glossary.md#runner)（见
[`runner.md`](runner.md)）给自动执行——但它们共用同一个 [Brain MCP](../glossary.md#brain-mcp)
与同一套[边界闸](../3-control/boundaries.md)，**不同的只有裁剪方式**。

## 座舱：给人的那条路

[Cockpit](../glossary.md#cockpit) 是四个部分：

| 部分 | 是什么 |
|---|---|
| `cockpit/contract/` | 公共契约，其中三份由编译生成 |
| `cockpit/panel/` | 面向创始人浏览器的服务进程 |
| `cockpit/gateway/` | 公网侧网关，隧道的另一端 |
| `cockpit/web/` | 一次性构建产物，由静态服务器发 |

**panel 和 gateway 是两个独立进程，按受众分**，不是按技术分层分：
panel 服务创始人的浏览器，gateway 服务任意机器上的[手](../glossary.md#hand)。

## 网关只转发，不理解

`cockpit/gateway/` 是唯一被允许经隧道触碰私域核心机的进程，它的纪律写在自己的说明里：
**纯转发——验准入、透传身份、把请求原样送到隧道另一端。不解析载荷、不做投影、
不落盘、不缓存正文。**

理由是攻陷面：公网机上一旦有私域数据的持久副本，拿下这台机器就等于拿下那份副本。
**转发式的攻陷只能拿到当时正穿过去的那些，且每次都在私域留审计。**

它零运行时依赖，只用语言内置模块（`cockpit/gateway/src/proxy.ts`，182 行）。
**公网机上少一个包就少一片供应链攻击面**——这条纪律 panel 也遵守。

## 三份编译生成的契约

`cockpit/contract/` 下 `brain-surface.gen.ts`（`cockpit/contract/session.ts`）·
`board-actions.gen.ts` · `mutation-approvals.gen.ts` 三份是从控制中心编译来的，不手写。
**座舱不持任何业务真相**：它显示什么、能点什么、点了要不要
[approval](../glossary.md#approval) 确认，全部来自 [`../3-control/`](../3-control/) 的发布物；
座舱本身的会话状态在 `cockpit/panel/src/capabilities.ts`。

其余两条路：[命令面](hand-agent.md)给交互中的手，[Runner](runner.md)给自动执行。
