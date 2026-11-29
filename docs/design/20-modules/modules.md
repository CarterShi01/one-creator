---
doc: design
title: "业务模块与事实权威"
status: current
summary: "十个业务模块按事实权威分界并与前端一级入口对应；能力树、HTTP、文件视图和 Agent 动作都是公开面的投影，不产生重复业务模型。"
canon: modules
last_reconciled: "2026-11-27"
acceptance_questions:
  - "Project、Task、Agent 和 Workspace 分别由谁解释？前端每个一级入口对应哪个后端模块？"
  - "Account 与 Authorization 的职责为何不同？"
  - "Automation 的收件箱与外部事件保存的是哪两类事实？"
  - "动作与公开协议如何进入 owner 的用例？"
  - "数据存在、能力披露和现场可用如何分别验证？"
---

# 业务模块与事实权威

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)、[Hand](../glossary.md#hand)。

[owner Module](../glossary.md#owner-module) 是事实的业务解释者，
不是某个 UI 页、MCP 根或存储目录的同义词。
[authority](../glossary.md#authority) 决定谁能解释和改变事实；Storage 负责保管，不替业务裁决。

## 1. 模块地图

业务模块是 `oc_app/modules` 下的十个目录：`account`、`agent`、`audit`、`authorization`、`automation`、
`project`、`space`、`system`、`team`、`work`。

| 事实 | 业务 owner | 边界 |
|---|---|---|
| 主题目录、递归子主题、材料、分类/来源/认可、类型与状态 | Project | 上下文目录，不登记 Agent 的本机执行目录；普通子目录不自动升格 |
| 稳定事项与成员归属、前置、分配、所选依据、Context、租约与 presence | Work | Task 可无 Project/Team；前置不改变归属，整体进展只是投影 |
| 可复用职责与方法、执行 Profile 子集、团队草案 | Team | 无 Hand 的方法也有效；成员不是在线 Agent；同一原生 Role/Skill 图治理 |
| 接入的 Agent：名册、会话（上传 → 方案 → 批准 → 应用）、自述、断开协调 | Agent | 登记与在场仍归 Work，身份与凭据仍归 Account；会话只存概括与提炼 |
| 账号、身份链接、凭据、Session与私有分享草稿/意图/本实例回执 | Account | 不以账号状态替代资源授权；不拥有Project/Team源内容 |
| Tenant、Membership、Scope、Role、capability | Authorization | 是业务实时授权边界 |
| 收件箱、中控、推送与唤醒、外部事件、Agent 上报的定时 | Automation（inbox / router / delivery / sources / reports） | 不带模型、不跑循环；执行归 Work；别的模块只经 `MessageSink` 写消息 |
| 业务与安全收据 | Audit | 只由 owner 在用例里写；对外只读 |
| 访问地址、版本更新、健康、安装合同与发布、套餐租约 | System（instance / health / distribution / plan） | 不凭投影取代现场；生成 manifest 不等于正式发布 |
| 文件树、版本、导入导出 | Space | 项目、团队写入回 owner；`agents/` 由 Agent 写 |
| 机器声明与查询 | substrate Machines | 与 Agent、项目执行目录分开 |

Runtime MCP 有六个根：`agent`、`project`、`work`、`team`、`automation`、`account`。
`agent` 根是 Agent 模块的入口，会话与自述都在这里。`automation` 根下按组件分子 [Role](../glossary.md#role)
（`inbox`、`router`、`sources`、`reports`）；中控连接只能看到
`automation/inbox`、`automation/router` 与 `automation/review`。Audit 与 System 没有 MCP 根。

## 2. 前端一级入口与后端模块

| 前端入口 | 页面 / 页签 | 拥有数据的后端模块 | 读到的其他模块 |
|---|---|---|---|
| **Agent** | 已连接 · 接入新 Agent；对象上的会话、自述、改名、断开 | `agent`（会话、自述、名册） | `account`（OAuth client、凭据、改名与断开的写入）、`work`（在场与租约）、`system/distribution`（接入说明 `/v1/distribution/setup`） |
| **项目** | 全部项目、类型管理、一个项目与资料 | `project` | `team`（必需类型成员）、`work`（项目任务）、`agent`（会话方案） |
| **工作** | 看板 · 依赖图、稳定事项、所选依据、租约 | `work` | `project/team`（有权、精确版本的资料/方法），`automation`（任务来源、中控代答） |
| **团队** | 我的团队、专家市场、一个成员、草案 | `team` | `account/sharing`（同一资源包/预览回执） |
| **自动化** | 中控 · 消息 · 执行 · 定时；通知设置 | `automation`（中控 = `router`，消息 = `inbox`，定时 = `reports`，推送设置 = `delivery`） | `work`（执行页的租约与派发） |
| **运行中心 › 概览** | 位置与访问地址、版本、自动更新 | `system/instance` | `system/plan`（套餐状态） |
| **运行中心 › 文件** | 空间文件夹、导入导出、历史 | `space` | `project`、`work`、`agent`、`team` 的只读投影 |
| **运行中心 › 成员** | 实例成员、角色、能力、项目访问 | `account` + `authorization` | — |
| **运行中心 › 运行状态** | 健康 · 架构 | `system/health`（存储健康）；架构图：`system`（`/v1/system/role-map`，HTTP 层组合） | `audit`（`GET /v1/receipts` 作为记录来源） |
| **用户中心** | 平台分享收件箱、发件箱、账号信息与绑定 | `account/sharing` + `account` | `project`/`team`（领域导出/导入）、已启用的官方Sharing |
| **右上角菜单** | OC 账户 ↗（跳官网）、退出登录（先确认） | 账户本身在官网（不是本实例）；退出登录：`account`（这台设备的会话撤销） | — |
| **应用设置**（左下）、**连接**（左上） | 通用 · 外观 · 关于与更新 · 诊断；这台电脑 → 连接 → 主机 | 这个应用本身（原生宿主），不是本实例 | `system/instance`（连接页读主机版本） |
| **登录** | 浏览器登录、设备授权、OAuth 同意页 | `account`（会话、设备、OAuth） | `authorization`（登录后的授权投影） |
| 页头铃铛与导航红点 | — | `automation/router`（`GET /v1/attention`） | `inbox` |

`space`与`authorization`没有自己的一级入口：前者在运行中心›文件，后者在运行中心›成员与授权判定。
Account的个人入口是用户中心，实例成员管理仍留运行中心；登录、Agent接入的已允许与退出登录继续使用同一身份权威。
平台收发件箱不是Automation inbox，不会因为新增导航而迁移或合并Agent工作消息。

## 3. 模块内部

模块通常分 `api/application/domain/adapters`：
[Module API](../glossary.md#module-api) 声明合同，
[Application](../glossary.md#application) 协调用例，
[Domain](../glossary.md#domain) 维护规则，
[Adapter](../glossary.md#adapter) 实现端口。
模块之间由公开 API、回调或端口协作，不因共享 SQLite 就互写表。

较大的模块（Automation、System）按组件分子包，每个组件内部再按需要分层；组件之间单向依赖，模块对外只有一个门面。
Automation 的组件在 `assembly.py` 里接线：收件箱的发布观察者是 delivery 的扇出，router 实现 delivery 定义的唤醒闸端口，
sources 像任何外部生产者一样经 `MessageSink` 写消息，reports 的结果 ref 校验由组装时注入。
组合根只传入跨模块端口（账号、工作、项目、审计、变更发布器、存储工厂、时钟）。
`check_domain_layout` 核对模块与组件的分层，`check_automation` 核对组件之间的 import 方向。

## 4. 投影不增加权威

能力声明、Human HTTP 和 Space 文件视图都进入相同 owner 用例。
资源动作是所属模块的 [Skill](../glossary.md#skill)，目录只提供短句，不保存“动作运行”。
Work 的 [Task DAG](../glossary.md#task-dag) 只有一套，
看板、Root 执行、HTTP 查询和独立 Autopilot 都使用它。
Project、Team、Work 分别回答「围绕什么」「可复用什么做法」「要推进哪件事」；
互相引用不转移归属、写权限、执行权或信任。Space 经各 owner 组合，不再有绕过 Project 的第二条正文写入链。
Project 资源 metadata 随同一 Content Store 保管并通过既有 CAS/Operation/History 记录；
Work 仅保存输入引用与版本，不建通用 Context 内核、万能 Node 或额外沉淀状态机。

已声明能力不代表已配置外部服务；生成 manifest 不代表正式发布或现场通过。
测试应分别覆盖模型、仓储、入站协议和真实连接，不能把其中一层的成功替代全部证据。

## 代码证据

- `oc_app/bootstrap/services.py:1`：真实模块对象图。
- `oc_app/bootstrap/storage.py:1`：业务 SQL schema 注册。
- `oc_app/modules/agent/api/facade.py:1`：Agent 模块的会话、自述与名册合同。
- `oc_app/modules/automation/api/producer.py:1`：别的模块写消息的唯一端口 `MessageSink`。
- `oc_app/modules/automation/assembly.py:1`：Automation 五个组件的模块内组装。
- `tools/verification/check_domain_layout.py:1`：模块与组件分层清单。
- `oc_app/modules/work/api/facade.py:1`：任务和租约合同。
- `oc_app/modules/space/application/service.py:1`：回 owner 的文件视图。
- `oc_app/capabilities/actions.py:1`：模块内动作。
