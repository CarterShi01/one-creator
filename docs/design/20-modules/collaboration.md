---
doc: design
title: "身份与协作：Account、Team、Hands、Audit"
status: current
summary: "协作模块把身份凭据、团队能力、Omnigent Hands 与审计收据分开治理，运行会话不再在 OC 内复制。"
canon_ref: modules
last_reconciled: "2026-08-30"
owns: [account, team, audit]
---

# 身份与协作

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、
[Hand](../glossary.md#hand)、[Host](../glossary.md#host)。

## 1. Account

Account 拥有账户、session 和 credential。它签发人类、Hand 与 bootstrap 等不同 credential kind，
在 claims 中携带项目 scope 和机器 label。认证器只验证并形成 [principal](../glossary.md#principal)；
具体资源授权仍由目标模块执行。

## 2. Team

Team 的 Contexture 原生 Profile/Role/Skill/Tool/Hand 声明描述“谁能做什么”；Module 保存
DraftDecision 等声明治理。声明经 catalog 投影成普通 DTO 供 Project、Automation 和 Cockpit 查询。
Team 的 active model 不包含 Squad 或运行时安装范围。automatic Task 选择一个 Profile，并冻结该 Profile 的 Hand；运行时再按
ProjectWorkspace 的 Machine 精确匹配同 Hand Runner。Team selector 只用于目录查询，不参与 Task 派发。
Team 不拥有 Project Task、机器位置或 Session 完成状态。

## 3. Hands 与 Omnigent

Omnigent 原生拥有 Agent、Host、Harness、Session、消息、批准、终端、文件与 usage。用户在 Workbench
手动切换 Agent，并可为同一 Agent 打开多个 Session。OC 的 Hands facade 只做受限的 inventory 和业务
引用，不保存 transcript 或复制 Session 状态机；Project 长链路仍用 Kanboard Task 跟踪。

## 4. Audit

Audit 追加不可变 receipt，记录 actor、动作、对象和结果。它用于追踪高影响操作和 Distribution 安装，
不承担业务对象的当前状态查询。失败的审计写必须按调用政策显式处理，不能默默伪造成功。

## 5. 边界示例

团队能力变更先形成 Draft，由可信主体决策后才进入运行治理；Agent 自己不能通过一条消息给自己
增加权限。Omnigent Session 回答“交互和执行怎样”，Kanboard Task 回答“业务工作处于什么状态”，
Task Session binding 只关联二者，不成为第三套状态机。

代码锚点：`oc_app/modules/account/application/service.py:16`、
`oc_app/modules/team/application/service.py:27`、`hands/control/application/service.py:1`、
`hands/task_sessions/application.py:1`、`oc_app/modules/audit/application/service.py:10`。
