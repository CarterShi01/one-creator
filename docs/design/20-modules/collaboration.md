---
doc: design
title: "身份与协作：Account、Team、Conversation、Agent Run、Audit"
status: current
summary: "协作模块把身份凭据、团队能力、对话、Agent 运行与审计收据分开治理，防止聊天或 Profile 成为万能业务容器。"
canon_ref: modules
last_reconciled: "2026-08-26"
owns: [account, team, conversation, agent-run, audit]
---

# 身份与协作

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)、[WorkItem](../glossary.md#workitem)。

## 1. Account

Account 拥有账户、session 和 credential。它签发人类、Runner 与 bootstrap 等不同 credential kind，
在 claims 中携带项目 scope 和机器 label。认证器只验证并形成 [principal](../glossary.md#principal)；
具体资源授权仍由目标模块执行。

## 2. Team

Team 分两部分：Contexture 原生 Profile/Role/Skill/Tool/Hand 声明描述“谁能做什么”；Module 保存 Squad、
Placement 和 DraftDecision 等运行治理。声明经 catalog 投影成普通 DTO 供 Project、Execution 和 Cockpit
查询。Team 不拥有 WorkItem 或 Card 完成状态。

## 3. Conversation 与 Agent Run

Conversation 保存会话和 turn，是可持续阅读的交互记录。Agent Run 保存一次受控 Agent 执行的状态、
消息、approve、clarify、cancel 和 scheduled dispatch。对话不是 run 状态机，run 消息也不替代业务
WorkItem ledger。

## 4. Audit

Audit 追加不可变 receipt，记录 actor、动作、对象和结果。它用于追踪高影响操作和 Distribution 安装，
不承担业务对象的当前状态查询。失败的审计写必须按调用政策显式处理，不能默默伪造成功。

## 5. 边界示例

团队能力变更先形成 Draft，由可信主体决策后才进入运行治理；Agent 自己不能通过一条聊天消息给自己
增加权限。一次 Agent Run 可以引用 Conversation 和 WorkItem，但三者分别回答“说了什么”“执行尝试
怎样”“业务改变是否完成”。

代码锚点：`oc_app/modules/account/application/service.py:16`、
`oc_app/modules/team/application/service.py:27`、`oc_app/modules/conversation/application/service.py:10`、
`oc_app/modules/agent_run/application/service.py:1`、`oc_app/modules/audit/application/service.py:10`。
