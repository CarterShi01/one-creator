---
doc: design
title: "业务模块与事实权威"
status: current
summary: "模块按事实权威分界；能力树、HTTP、文件视图和 Agent 动作都是公开面的投影，不产生重复业务模型。"
canon: modules
last_reconciled: "2026-11-12"
acceptance_questions:
  - "Project、Task、Agent 和 Workspace 分别由谁解释？"
  - "Account 与 Authorization 的职责为何不同？"
  - "Information 与 Message 保存的是哪两类事实？"
  - "动作与公开协议如何进入 owner 的用例？"
  - "数据存在、能力披露和现场可用如何分别验证？"
---

# 业务模块与事实权威

[owner Module](../glossary.md#owner-module) 是事实的业务解释者，
不是某个 UI 页、MCP 根或存储目录的同义词。
[authority](../glossary.md#authority) 决定谁能解释和改变事实；Storage 负责保管，不替业务裁决。

## 1. 模块地图

| 事实 | 业务 owner / 公开面 | 边界 |
|---|---|---|
| 项目树、类型、标签、状态、内容政策 | Project | 项目不是机器目录 |
| 项目内意图与规范图 | Project Intent | 不拥有 Task 的依赖 |
| 来源覆盖、审阅计划与应用回执 | Reconciliation | 不建立第二份会话数据库 |
| Task、依赖、分配、Context、租约与 presence | Work | Task 可以没有 Project |
| Profile、资源、团队草稿与能力建设 | Team | Profile 不是运行中的 Agent |
| 账号、身份链接、凭据与 Session | Account | 不以账号状态替代资源授权 |
| Tenant、Membership、Scope、Role、capability | Authorization | 是业务实时授权边界 |
| 外部事件、处理轨迹、投递意图 | Information | 不等于个人 Inbox |
| 个人持久消息与收件处置 | Message | 不拥有被引用的业务对象；界面上是自动化的收件箱 |
| 中控席位、说明书与处理记录 | Automation | 消息归 Message，执行归 Work；不带模型、不跑循环 |
| 外部常驻能力、自动化与连接的上报 | Resident | 不运行 Provider 的日程 |
| 业务与安全收据 | Audit | 不替 owner 改业务状态 |
| 运营声明和健康投影 | Operations | 不凭投影取代现场 |
| 安装合同、manifest 与 bundle 读取 | Distribution | 不等于正式发布证明 |
| 文件树、版本、导入导出 | Space | 项目、团队写入回 owner |
| 机器声明与查询 | substrate Machines | 与 Agent、项目执行目录分开 |

`agent` 根 [Role](../glossary.md#role) 是跨 Work、Resident、Account 的组合入口，没有独立 Agent 仓储。
Plan 管能力使用门，Notifications 管发送通道；它们不改变上述事实归属。

## 2. 模块内部

模块通常分 `api/application/domain/adapters`：
[Module API](../glossary.md#module-api) 声明合同，
[Application](../glossary.md#application) 协调用例，
[Domain](../glossary.md#domain) 维护规则，
[Adapter](../glossary.md#adapter) 实现端口。
模块之间由公开 API、回调或端口协作，不因共享 SQLite 就互写表。

## 3. 投影不增加权威

能力声明、Human HTTP 和 Space 文件视图都进入相同 owner 用例。
资源动作是所属模块的 [Skill](../glossary.md#skill)，目录只提供短句，不保存“动作运行”。
Work 的 [Task DAG](../glossary.md#task-dag) 只有一套，
看板、Root 执行、HTTP 查询和独立 Autopilot 都使用它。

已声明能力不代表已配置外部服务；生成 manifest 不代表正式发布或现场通过。
测试应分别覆盖模型、仓储、入站协议和真实连接，不能把其中一层的成功替代全部证据。

## 代码证据

- `oc_app/bootstrap/services.py:1`：真实模块对象图。
- `oc_app/bootstrap/storage.py:1`：业务 SQL schema 注册。
- `oc_app/capabilities/agent/role.py:1`：无独立数据的 Agent 入口。
- `oc_app/modules/work/api/facade.py:1`：任务和租约合同。
- `oc_app/modules/space/application/service.py:1`：回 owner 的文件视图。
- `oc_app/capabilities/actions.py:1`：模块内动作。
