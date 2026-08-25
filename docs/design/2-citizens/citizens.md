---
doc: design
title: "业务事实与模块 — 谁拥有事实，谁可以改变它"
status: current
domains: [architecture, desk, goal, infra, memory, notebook, project, project-intent, team, workitem]
canon: citizens
owns: [oc-app-modules]
summary: "OC App 是能力型模块化单体：每类业务事实只有一个 owner module；模块通过稳定 API 公开命令、查询与 DTO，Capability、HTTP 和机器协议只是并列入站适配器。"
acceptance_questions:
  - "系统怎样保证一类业务事实只有一个 owner？"
  - "Capability、Module API、Application、Domain、Adapter 各负责什么？"
  - "模块之间可以怎样依赖，哪些跨层导入被禁止？"
  - "新增一类业务事实时，代码和验证应落在哪里？"
  - "Goal 到 Execution 的业务主链中每层分别拥有什么？"
last_reconciled: "2026-08-25"
---

# 业务事实与模块

术语：[Capability](../glossary.md#capability) · [Module](../glossary.md#module) ·
[Module API](../glossary.md#module-api) · [Application](../glossary.md#application) ·
[Domain](../glossary.md#domain) · [Adapter](../glossary.md#adapter) · [Host](../glossary.md#host) ·
[Goal](../glossary.md#goal) · [Project](../glossary.md#project) ·
[Project Intent](../glossary.md#project-intent) · [WorkItem](../glossary.md#workitem) ·
[Work Unit](../glossary.md#work-unit) · [Team](../glossary.md#team) · [Hand](../glossary.md#hand) ·
[Runner](../glossary.md#runner) · [Provider](../glossary.md#provider) · [Storage](../glossary.md#storage) ·
[principal](../glossary.md#principal)

## 这一枝解决什么问题

系统需要明确回答：一项事实由谁解释、谁能写、谁负责状态迁移。若页面、工具和外部系统各保存一份，
同一个问题会得到多个答案。OC 因此把事实按生命周期拆给细粒度模块，每类事实只有一个 owner；
所有入口都调用 owner 的公开 API。

## “一级公民”是事实所有权，不是框架基类

[一级公民](../glossary.md#一级公民)表示一类可独立寻址、校验和治理的业务事实。每个领域以独立
Module 表达，公开边界是 `oc_app/modules/<name>/api/`。一个模块可以很薄，但不能因为实现简单就把
事实塞进别人的目录。

当前 `oc_app/modules/` 有以下 owner：

| 模块 | 拥有的事实或职责 | 权威/外部边界 |
|---|---|---|
| `account` | Account、Credential、Session 身份 | 账号与凭据 store |
| `goal` | Area、Goal、Focus、注意力配额 | OC Object DB |
| `project` | Project、成员、可见性、组件与上下文配置 | OC Object DB；声明 YAML 是只读输入 |
| `project_intent` | 项目规范图、节点状态与关系 | OC Object DB |
| `workitem` | 目标、验收、ledger、runtime binding | OC Object DB + Work Unit |
| `work_plan` | Card、依赖与计划操作 | Kanboard adapter；Work Unit 给出本地路径 |
| `execution` | claim、lease、HITL、完成/阻塞收敛 | Prefect 与 Runner 是执行端口 |
| `team` | roster 投影、Squad、Placement、DraftDecision | Profile/Skill/Hand 来自 Capability 声明 |
| `memory` | 项目/全局长期记忆与单期正文写面 | Storage 托管的 Markdown |
| `notebook` | 笔记索引、读取、搜索与 capture | 外部 Markdown Git authority |
| `workspace` | Desk 与 Work Unit 文件生命周期 | Storage filesystem/Git |
| `conversation` | Conversation 与 turn | principal-owned repository |
| `schedule` | Schedule 所有权与生命周期 | Hermes cron provider |
| `agent_run` | Hermes run、事件、审批与澄清 | Hermes Agent runtime |
| `activity` | Presence、Observation、Freshness | OC Object DB；观测不是业务权威 |
| `audit` | append-only receipt | OC Object DB |
| `architecture` | 系统模型的只读查询 | 仓内生成的 system model |
| `infra` | Machine、Component、HandSeat、Expectation、Procedure | 仓内声明图；零运行时写口 |
| `distribution` | release、manifest、artifact 与安装 receipt | 预构建发布物 + Audit |
| `content_ingress` | 入站内容的信任分级、路由与执行门 | policy + extractor adapters；无公共 Capability |

目录是否叫 `2-citizens` 不决定运行结构；上表以
`oc_app/bootstrap/services.py:68` 组装的真实对象图和 `oc_app/modules/` 的受检目录为准。

## 一项能力怎样运行

每个复杂模块使用四层；简单模块可以少文件，不能改变依赖方向：

```text
Capability / HTTP API / Machine API
                 │
                 ▼
modules/<name>/api          稳定命令、查询、DTO、公开错误
                 │
                 ▼
application                 用例、授权、事务、幂等、跨模块协调、outbound Port
                 │
                 ▼
domain                      实体、值对象、状态机与不变量；纯业务代码
                 ▲
                 │ implements
adapters                    Object DB、Storage、Git、Kanboard、Prefect、Hermes、外部 API
```

- `api` 是进程内业务合同，不是 HTTP；例如 `oc_app/modules/workitem/api/facade.py:8`。
- `application` 实现用例并依赖 Port；例如 `oc_app/modules/project/application/service.py:22`。
- `domain` 不知道 Contexture、ASGI、数据库或 Provider；例如
  `oc_app/modules/goal/domain/policies.py:34`。
- `adapters` 翻译外部事实和错误，不决定业务策略。

[Capability](../glossary.md#capability)只负责 Agent 侧发现、schema 与调用；它必须调用同名 Module API。
人的 REST 路由与 Runner 机器协议也直接调用 Module API，不绕 Capability，也不碰 Repository。

## 跨模块通信

模块之间只允许导入对方的 `api`：同步 Query 用于立即需要的事实，同步 Command 用于立即需要结果的
动作，真正的后续反应才使用事件。依赖图必须无环；循环应通过明确的 workflow owner、投影或更准确的
模块边界解决，不能用导入内部实现绕过去。

以下规则由 `tools/architecture/check_oc_app_architecture.py:99` 守住：

- Capability 只能导入同名模块的 `api`；
- 模块跨边界只能导入对方 `api`；
- `api` 不依赖本模块内部实现；Application 不依赖 Adapter；
- Domain 不依赖 Contexture、Platform 或任何外层；
- HTTP/Machine API 不依赖 Capability；Host 不依赖任何业务模块；
- `platform` 与 `kernel` 不反向依赖业务和入站层。

## 业务主链

```text
Goal（为什么）
  └─ Project（持续在哪条线上）
      ├─ Project Intent（这条线内部什么该是什么样）
      └─ WorkItem（一次有验收的业务改变）
          ├─ Work Unit（本期上下文和产出）
          └─ WorkPlan Card DAG（执行拆分）
              └─ Execution / Runner（领取、运行、收敛）
```

只有 [WorkItem](../glossary.md#workitem) 回答“这件事完成了吗”。Team 回答谁来做，Storage 回答字节
住哪，Activity 只报告观测；三者都不夺取 WorkItem 的完成事实。

## 新增或改变一个模块

1. 先写清它独占的事实、生命周期、authority 和明确不拥有的东西。
2. 建 `api/application/domain/adapters` 四层；只有确实为空的实现文件可以省略，层级目录不能省。
3. 为 Agent 公开时建同名 `capabilities/<name>`；仅供 webhook/运维使用的模块不强造 Capability。
4. 人面加入显式 HTTP 闭集，机器面加入独立 protocol adapter；二者只调用 Module API。
5. 在 `bootstrap` 组合具体实现，并补模块合同、两面 parity 与 authority 测试。
6. 运行 `uv run python tools/architecture/check_oc_app_architecture.py` 和
   `uv run python -m oc_app.tests.check_application_root`。

实现锚点：`oc_app/bootstrap/application.py:56`、`oc_app/bootstrap/services.py:68`、
`tools/architecture/check_oc_app_architecture.py:22`、`oc_app/tests/check_application_root.py:18`。
